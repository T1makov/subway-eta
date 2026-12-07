#!/usr/bin/env python3
"""
Turn one day of raw feed snapshots into two tables (parquet):

  predictions_<feed>_<date>.parquet
      One row per (snapshot, trip, upcoming stop) for snapshots sampled every
      --every-sec seconds and stops at most --max-horizon-min ahead: the MTA's
      predicted time plus what the feed said about the train at that moment.

  arrivals_<feed>_<date>.parquet
      One row per (trip, stop) the train was observed at, using every snapshot:
        arrived_ts   first train-position report STOPPED_AT that stop
                     (vehicle timestamp) -- used as the actual arrival
        departed_ts  the time the feed keeps for that stop once the train has
                     passed it (v2 keeps past stops) -- roughly the departure

Snapshots whose feed timestamp did not advance since the previous snapshot, or
that are more than 5 minutes older than their save time, are skipped (the MTA
occasionally serves a frozen feed).

Trips are identified by start_date + trip_id, since trip IDs repeat every day.

Run:  python3 parse_snapshots.py RAW_DAY.tar.xz --feed v2_1234567 --out data/parsed
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from google.transit import gtfs_realtime_pb2

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "logger"))
from pack_days import iter_snapshots  # noqa: E402

STOPPED_AT = gtfs_realtime_pb2.VehiclePosition.STOPPED_AT
MAX_STALE_S = 300


def parse_day(path: Path, every_sec: int, max_horizon_s: int):
    day = path.name[:10]
    preds = {k: [] for k in ("snap_ts", "forecast_seen_ts", "trip_uid", "route", "direction", "stop_id", "stop_seq",
                             "pred_ts", "veh_ts", "veh_status", "veh_stop_seq", "trip_start_s")}
    arrived: dict[tuple[str, str], int] = {}
    departed: dict[tuple[str, str], int] = {}
    arrival_seen = {}
    first_departure = {}
    departure_seen = {}
    route_of: dict[str, str] = {}
    last_header = None
    stats = {"snapshots": 0, "skipped_frozen": 0, "skipped_stale": 0, "sampled": 0}

    for name, raw in iter_snapshots(path):
        stats["snapshots"] += 1
        saved = datetime.strptime(f"{day} {name[:6]}", "%Y-%m-%d %H%M%S").replace(tzinfo=timezone.utc).timestamp()
        msg = gtfs_realtime_pb2.FeedMessage()
        msg.ParseFromString(raw)
        ts = msg.header.timestamp
        if ts == last_header:
            stats["skipped_frozen"] += 1
            continue
        last_header = ts
        if saved - ts > MAX_STALE_S:
            stats["skipped_stale"] += 1
            continue
        sample = int(saved) % every_sec == 0
        stats["sampled"] += sample

        # Train positions first (needed as features for the predictions below).
        vpos = {}
        for e in msg.entity:
            if not e.HasField("vehicle"):
                continue
            v = e.vehicle
            uid = f"{v.trip.start_date}_{v.trip.trip_id}"
            vpos[uid] = (v.timestamp, int(v.current_status), v.current_stop_sequence)
            if v.current_status == STOPPED_AT and v.stop_id:
                key = (uid, v.stop_id)
                if key not in arrived:
                    arrived[key] = v.timestamp or ts
                    arrival_seen[key] = int(saved)

        for e in msg.entity:
            if not e.HasField("trip_update"):
                continue
            tu = e.trip_update
            trip = tu.trip
            uid = f"{trip.start_date}_{trip.trip_id}"
            route_of[uid] = trip.route_id
            vt, vs, vseq = vpos.get(uid, (0, -1, -1))
            # trip_id starts with scheduled origin departure in 1/100 min after midnight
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
                    departed[key] = t  # retrospective scoring proxy
                    if key not in first_departure:
                        first_departure[key] = t
                        departure_seen[key] = int(saved)
                    continue
                if sample and t - ts <= max_horizon_s:
                    preds["snap_ts"].append(ts)
                    preds["forecast_seen_ts"].append(int(saved))
                    preds["trip_uid"].append(uid)
                    preds["route"].append(trip.route_id)
                    preds["direction"].append(trip.direction_id)
                    preds["stop_id"].append(u.stop_id)
                    preds["stop_seq"].append(u.stop_sequence)
                    preds["pred_ts"].append(t)
                    preds["veh_ts"].append(vt)
                    preds["veh_status"].append(vs)
                    preds["veh_stop_seq"].append(vseq)
                    preds["trip_start_s"].append(start_s)

    keys = sorted(set(arrived) | set(departed))
    arrivals = {
        "trip_uid": [k[0] for k in keys],
        "stop_id": [k[1] for k in keys],
        "route": [route_of.get(k[0], "") for k in keys],
        "arrived_ts": [arrived.get(k) for k in keys],
        "departed_ts": [departed.get(k) for k in keys],
        "arrival_seen_ts": [arrival_seen.get(k) for k in keys],
        "first_departed_ts": [first_departure.get(k) for k in keys],
        "departure_seen_ts": [departure_seen.get(k) for k in keys],
    }
    return preds, arrivals, stats


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("archive", type=Path)
    p.add_argument("--feed", required=True, help="label used in output names, e.g. v2_1234567")
    p.add_argument("--out", type=Path, default=Path("data/parsed"))
    p.add_argument("--every-sec", type=int, default=120, help="sample predictions every N seconds")
    p.add_argument("--max-horizon-min", type=int, default=30)
    args = p.parse_args()

    day = args.archive.name[:10]
    preds, arrivals, stats = parse_day(args.archive, args.every_sec, args.max_horizon_min * 60)
    args.out.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.table(preds), args.out / f"predictions_{args.feed}_{day}.parquet")
    pq.write_table(pa.table({k: pa.array(v, type=pa.int64()) if k.endswith("_ts") else v
                             for k, v in arrivals.items()}), args.out / f"arrivals_{args.feed}_{day}.parquet")
    n_arr = sum(a is not None for a in arrivals["arrived_ts"])
    print(f"{day}: {stats['snapshots']} snapshots ({stats['skipped_frozen']} frozen, "
          f"{stats['skipped_stale']} stale skipped), {stats['sampled']} sampled -> "
          f"{len(preds['snap_ts'])} prediction rows, {n_arr} observed arrivals, "
          f"{len(arrivals['trip_uid'])} trip-stops")


if __name__ == "__main__":
    main()
