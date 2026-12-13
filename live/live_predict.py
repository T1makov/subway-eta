#!/usr/bin/env python3
"""
Shadow-mode live test: run the frozen models on the 1-7 line feed as it arrives.

Every time the logger saves a new v2/1234567 snapshot, this script reads it from
disk (it makes no requests to the MTA itself), updates its running state, and
every 120 s of feed time (the same sampling as training) writes one row per
(train, upcoming stop within 30 min) with:

  the MTA's predicted time, each model variant's departure and arrival
  corrections (columns corr_departure__<variant>, corr_arrival__<variant>), the
  recent-error inputs, and written_ts -- the wall-clock time the row was written.

Several model variants run on the same snapshots, so they are scored on exactly
the same trains. Each variant is a folder holding v0_departure_model.txt and
v0_arrival_model.txt; the folder name is the variant name.

Nothing here looks at the future: the predictions are on disk before the trains
reach the stops. score_live.py grades them later against what actually happened.

The feature code mirrors ingest/parse_snapshots.py + models/train_v0.py exactly
(same parsing, same as-of recent-error rule); check_parity.py replays an archived
day through this class and compares against the offline pipeline row by row.

Run (on the server):
  python3 live_predict.py --data-dir /srv/subway-data --models-dir /opt/subway-live/models
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import logging
import signal
import sys
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from google.transit import gtfs_realtime_pb2

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "models"))  # running from the repo
sys.path.insert(0, str(Path(__file__).resolve().parent))                  # on the server: copied alongside
from train_v0 import FEATURES, add_features  # noqa: E402  (same feature code as training)

FEED = ("v2", "1234567")
STOPPED_AT = gtfs_realtime_pb2.VehiclePosition.STOPPED_AT
MAX_STALE_S = 300          # parse_snapshots.py: skip snapshots >5 min older than their save time
EVERY_S = 120              # parse_snapshots.py --every-sec default
MAX_HORIZON_S = 1800       # parse_snapshots.py --max-horizon-min 30
WINDOW_S = 900             # train_v0.add_recent_errors window
HIST_KEEP_S = 3600         # forecasts older than this can no longer enter the 15-min window
STATE_KEEP_S = 3 * 3600    # forget stop events seen this long ago
SETTLE_S = 25              # only read snapshots at least this old (the logger may still be retrying)

BASE_COLS = ["forecast_seen_ts", "snap_ts", "trip_uid", "route", "direction", "stop_id", "pred_ts", "horizon_s",
             "rec_dep_mean", "rec_dep_n", "rec_arr_mean", "rec_arr_n"]
TARGETS = ("departure", "arrival")

log = logging.getLogger("live")


class LiveState:
    """Running state built from snapshots in time order; predicts on sampled snapshots."""

    def __init__(self, variants: dict[str, dict[str, lgb.Booster]]):
        self.variants = variants  # name -> {"departure": booster, "arrival": booster}
        self.last_header = None
        self.arrived: dict[tuple[str, str], tuple[int, int]] = {}     # key -> (arrived_ts, arrival_seen_ts)
        self.first_dep: dict[tuple[str, str], tuple[int, int]] = {}   # key -> (first_departed_ts, seen)
        # History of sampled 5-10 min forecasts: (route, direction, key, pred_ts, snap_ts, forecast_seen_ts)
        self.hist: deque = deque()
        self.last_prune = 0

    # -- parsing, mirrors parse_snapshots.parse_day ---------------------------------------
    def process(self, saved: int, raw: bytes, predict: bool = True) -> pd.DataFrame | None:
        msg = gtfs_realtime_pb2.FeedMessage()
        msg.ParseFromString(raw)
        ts = msg.header.timestamp
        if ts == self.last_header:
            return None  # frozen feed
        self.last_header = ts
        if saved - ts > MAX_STALE_S:
            return None  # stale
        sample = saved % EVERY_S == 0

        vpos = {}
        for e in msg.entity:
            if not e.HasField("vehicle"):
                continue
            v = e.vehicle
            uid = f"{v.trip.start_date}_{v.trip.trip_id}"
            vpos[uid] = (v.timestamp, int(v.current_status), v.current_stop_sequence)
            if v.current_status == STOPPED_AT and v.stop_id:
                key = (uid, v.stop_id)
                if key not in self.arrived:
                    self.arrived[key] = (v.timestamp or ts, saved)

        rows = []
        for e in msg.entity:
            if not e.HasField("trip_update"):
                continue
            tu = e.trip_update
            trip = tu.trip
            uid = f"{trip.start_date}_{trip.trip_id}"
            vt, vs, vseq = vpos.get(uid, (0, -1, -1))
            try:
                start_s = int(int(trip.trip_id[:6]) * 0.6)
            except ValueError:
                start_s = -1
            for u in tu.stop_time_update:
                t = u.arrival.time or u.departure.time
                if not t:
                    continue
                if t < ts - 30:
                    key = (uid, u.stop_id)
                    if key not in self.first_dep:
                        self.first_dep[key] = (t, saved)
                    continue
                if sample and t - ts <= MAX_HORIZON_S:
                    rows.append((ts, saved, uid, trip.route_id, trip.direction_id, u.stop_id, u.stop_sequence,
                                 t, vt, vs, vseq, start_s))

        if saved - self.last_prune > 600:
            self._prune(saved)
        if not rows:
            return None
        df = pd.DataFrame(rows, columns=["snap_ts", "forecast_seen_ts", "trip_uid", "route", "direction", "stop_id",
                                         "stop_seq", "pred_ts", "veh_ts", "veh_status", "veh_stop_seq",
                                         "trip_start_s"])
        df["horizon_s"] = df["pred_ts"] - df["snap_ts"]
        # Recent errors use only forecasts from *earlier* snapshots (the current one can't have
        # resolved yet), so compute features before adding this snapshot to the history.
        rec = {t: self._recent(saved, t) for t in ("departure", "arrival")}
        h = df[(df["horizon_s"] >= 300) & (df["horizon_s"] < 600)]
        for r in h.itertuples(index=False):
            self.hist.append((r.route, r.direction, (r.trip_uid, r.stop_id), r.pred_ts, r.snap_ts, saved))
        if not predict:
            return None
        return self._predict(df, rec)

    # -- as-of recent errors, mirrors train_v0.add_recent_errors + asof.rolling_available ----
    def _recent(self, snap: int, target: str) -> dict[tuple[str, int], tuple[float, int]]:
        sums: dict[tuple[str, int], list] = {}
        for route, direction, key, pred_ts, snap_ts, fseen in self.hist:
            a = self.arrived.get(key)
            if a is None or not a[0] > snap_ts:   # build_dataset: matched, and arrived after the snapshot
                continue
            arr_ts, arr_seen = a
            if target == "departure":
                d = self.first_dep.get(key)
                if d is None:
                    continue
                event, ready = d[0], max(d[1], arr_seen, fseen)
            else:
                event, ready = arr_ts, max(arr_seen, fseen)
            err = event - pred_ts
            if abs(err) > 900:
                continue
            start = max(ready, event)
            if start <= snap < max(start, event + WINDOW_S):
                s = sums.setdefault((route, direction), [0.0, 0])
                s[0] += err
                s[1] += 1
        return {k: (v[0] / v[1], v[1]) for k, v in sums.items()}

    def _predict(self, df: pd.DataFrame, rec: dict) -> pd.DataFrame:
        for c in ("trip_uid", "route", "stop_id"):
            df[c] = df[c].astype("category")
        for c in ("snap_ts", "pred_ts", "veh_ts", "horizon_s"):
            df[c] = df[c].astype("int64")
        for c in ("direction", "veh_status"):
            df[c] = df[c].astype("int8")
        for c in ("stop_seq", "veh_stop_seq"):
            df[c] = df[c].astype("int16")
        df["trip_start_s"] = df["trip_start_s"].astype("int32")
        df["_unknown"] = np.int64(0)
        df = add_features(df, "_unknown")
        df["veh_status"] = df["veh_status"].astype("category")
        keys = list(zip(df["route"].astype(str), df["direction"].astype(int)))
        out = df[["forecast_seen_ts", "snap_ts", "trip_uid", "route", "direction", "stop_id", "pred_ts",
                  "horizon_s"]].copy()
        for target, short in (("departure", "dep"), ("arrival", "arr")):
            r = rec[target]
            df["recent_err_mean"] = np.array([r.get(k, (np.nan, 0))[0] for k in keys], dtype="float32")
            df["recent_err_n"] = np.array([r.get(k, (np.nan, 0))[1] for k in keys], dtype="int32")
            out[f"rec_{short}_mean"] = df["recent_err_mean"].to_numpy()
            out[f"rec_{short}_n"] = df["recent_err_n"].to_numpy()
            X = df[FEATURES]
            for name, models in self.variants.items():
                out[f"corr_{target}__{name}"] = models[target].predict(X).astype("float32")
        return out

    def _prune(self, now: int) -> None:
        self.last_prune = now
        while self.hist and self.hist[0][5] < now - HIST_KEEP_S:
            self.hist.popleft()
        for d in (self.arrived, self.first_dep):
            for k in [k for k, v in d.items() if v[1] < now - STATE_KEEP_S]:
                del d[k]


# -- file following ---------------------------------------------------------------------------
def saved_epoch(day: str, name: str) -> int:
    return int(datetime.strptime(f"{day} {name}", "%Y-%m-%d %H%M%S").replace(tzinfo=timezone.utc).timestamp())


def snapshots_between(raw_dir: Path, start: int, end: int):
    """(saved, path) for snapshot files with start < saved <= end, in time order."""
    d0 = datetime.fromtimestamp(start, timezone.utc).date()
    d1 = datetime.fromtimestamp(end, timezone.utc).date()
    out = []
    day = d0
    while day <= d1:
        folder = raw_dir / day.isoformat()
        if folder.is_dir():
            for f in folder.glob("*.pb.gz"):
                s = saved_epoch(day.isoformat(), f.name[:6])
                if start < s <= end:
                    out.append((s, f))
        day += timedelta(days=1)
    return sorted(out)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--data-dir", type=Path, default=Path("/srv/subway-data"))
    p.add_argument("--models-dir", type=Path, required=True,
                   help="one sub-folder per variant, each with v0_departure_model.txt and v0_arrival_model.txt")
    p.add_argument("--warmup-min", type=int, default=60, help="replay this much recent history at start")
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    raw_dir = args.data_dir / "raw" / FEED[0] / FEED[1]
    out_dir = args.data_dir / "live"
    out_dir.mkdir(parents=True, exist_ok=True)
    variants, hashes = {}, {}
    for folder in sorted(d for d in args.models_dir.iterdir() if d.is_dir()):
        paths = {t: folder / f"v0_{t}_model.txt" for t in TARGETS}
        if all(p.exists() for p in paths.values()):
            variants[folder.name] = {t: lgb.Booster(model_file=str(p)) for t, p in paths.items()}
            hashes[folder.name] = {t: sha256(p) for t, p in paths.items()}
    if not variants:
        sys.exit(f"no model variants found in {args.models_dir}")
    meta = {"started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "variants": hashes}
    with open(out_dir / "runs.jsonl", "a") as f:
        f.write(json.dumps(meta) + "\n")
    log.info("variants: %s", ", ".join(variants))

    state = LiveState(variants)
    corr_cols = [f"corr_{t}__{n}" for t in TARGETS for n in variants]
    out_cols = BASE_COLS + corr_cols + ["written_ts"]
    stop = {"flag": False}
    signal.signal(signal.SIGTERM, lambda *_: stop.update(flag=True))

    now = int(time.time()) - SETTLE_S
    cursor = now - args.warmup_min * 60
    for saved, f in snapshots_between(raw_dir, cursor, now):  # warm-up: build state, write nothing
        state.process(saved, gzip.decompress(f.read_bytes()), predict=False)
        cursor = saved
    log.info("warm-up done through %s", datetime.fromtimestamp(cursor, timezone.utc).strftime("%H:%M:%S"))

    written = 0
    last_report = time.time()
    while not stop["flag"]:
        now = int(time.time()) - SETTLE_S
        for saved, f in snapshots_between(raw_dir, cursor, now):
            try:
                out = state.process(saved, gzip.decompress(f.read_bytes()))
            except Exception as e:  # keep going; one bad snapshot shouldn't stop the test
                log.warning("snapshot %s failed: %s: %s", f.name, type(e).__name__, e)
                out = None
            cursor = saved
            if out is not None and len(out):
                out["written_ts"] = int(time.time())
                day = datetime.fromtimestamp(saved, timezone.utc).date().isoformat()
                # One file per UTC day and set of variants, so columns never change inside a file.
                path = out_dir / f"{day}__{'+'.join(variants)}.csv.gz"
                header = not path.exists()
                with gzip.open(path, "at") as g:   # appended gzip members; pandas reads them as one file
                    out[out_cols].to_csv(g, header=header, index=False, float_format="%.1f")
                written += len(out)
        if time.time() - last_report > 3600:
            log.info("wrote %d predictions in the last hour; tracking %d forecasts, %d stop events",
                     written, len(state.hist), len(state.arrived) + len(state.first_dep))
            written, last_report = 0, time.time()
        time.sleep(3)


if __name__ == "__main__":
    main()
