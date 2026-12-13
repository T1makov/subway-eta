#!/usr/bin/env python3
"""
Check that the live predictor computes exactly what the offline pipeline computes.

Replays one archived UTC day through live_predict.LiveState, snapshot by snapshot,
and compares its features and predictions with the offline path (dataset built by
ingest/ -> train_v0.add_features + add_recent_errors -> same model) on the rows both
produce. The first hour is skipped: the replay starts with empty state, while the
offline features can use the previous day's history.

Run:  python3 live/check_parity.py --archive data/raw/v2/1234567/2026-12-10.tar.xz \
          --data data/ds_v2_1234567.parquet --models results/frozen_asof
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "live"))
sys.path.insert(0, str(ROOT / "models"))
sys.path.insert(0, str(ROOT / "logger"))
from live_predict import LiveState  # noqa: E402
from pack_days import iter_snapshots  # noqa: E402
from train_v0 import FEATURES, add_features, add_recent_errors  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--archive", type=Path, required=True)
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--models", type=Path, required=True)
    p.add_argument("--skip-min", type=int, default=60)
    a = p.parse_args()

    models = {t: lgb.Booster(model_file=str(a.models / f"v0_{t}_model.txt")) for t in ("departure", "arrival")}
    day = a.archive.name[:10]
    t0 = int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp())
    lo, hi = t0 + a.skip_min * 60, t0 + 86400

    state = LiveState({"frozen": models})
    parts = []
    for name, raw in iter_snapshots(a.archive):
        saved = t0 + int(name[:2]) * 3600 + int(name[2:4]) * 60 + int(name[4:6])
        out = state.process(saved, raw, predict=saved >= lo)
        if out is not None:
            parts.append(out)
    live = pd.concat(parts, ignore_index=True)
    for c in ("trip_uid", "route", "stop_id"):
        live[c] = live[c].astype(str)
    print(f"live replay: {len(live):,} predictions from {live['forecast_seen_ts'].nunique()} sampled snapshots")

    cols = ["snap_ts", "forecast_seen_ts", "trip_uid", "route", "direction", "stop_id", "stop_seq", "pred_ts",
            "veh_ts", "veh_status", "veh_stop_seq", "trip_start_s", "horizon_s", "departed_ts",
            "arrived_ts", "arrival_seen_ts", "first_departed_ts", "departure_seen_ts"]
    ds = pd.read_parquet(a.data, columns=cols, filters=[("forecast_seen_ts", ">=", lo - 3600),
                                                         ("forecast_seen_ts", "<", hi)])
    history = ds[["forecast_seen_ts", "route", "direction", "pred_ts", "horizon_s",
                  "arrived_ts", "arrival_seen_ts", "first_departed_ts", "departure_seen_ts"]]
    off = ds[ds["forecast_seen_ts"] >= lo].copy()
    for c in ("trip_uid", "route", "stop_id"):
        off[c] = off[c].astype("category")
    for c in ("snap_ts", "pred_ts", "veh_ts", "horizon_s"):
        off[c] = off[c].astype("int64")
    for c in ("direction", "veh_status"):
        off[c] = off[c].astype("int8")
    for c in ("stop_seq", "veh_stop_seq"):
        off[c] = off[c].astype("int16")
    off["trip_start_s"] = off["trip_start_s"].astype("int32")
    off["_unknown"] = np.int64(0)
    off = add_features(off, "_unknown")
    res = off[["forecast_seen_ts", "trip_uid", "stop_id", "pred_ts"]].copy()
    for target, tcol, short in (("departure", "departed_ts", "dep"), ("arrival", "arrived_ts", "arr")):
        f = add_recent_errors(off.copy(), tcol, history=history)
        f["veh_status"] = f["veh_status"].astype("category")
        res[f"off_corr_{target}"] = models[target].predict(f[FEATURES]).astype("float32")
        res[f"off_rec_{short}_mean"] = f["recent_err_mean"].to_numpy()
        res[f"off_rec_{short}_n"] = f["recent_err_n"].to_numpy()
    for c in ("trip_uid", "stop_id"):
        res[c] = res[c].astype(str)
    print(f"offline pipeline: {len(res):,} rows (only stops the train later reached)")

    m = res.merge(live, on=["forecast_seen_ts", "trip_uid", "stop_id"], how="left", suffixes=("", "_live"))
    print(f"offline rows found in the live replay: {m['corr_departure__frozen'].notna().mean():.4%}")
    for tg in ("departure", "arrival"):
        m[f"corr_{tg}"] = m[f"corr_{tg}__frozen"]
    m = m.dropna(subset=["corr_departure"])
    ok = True
    print(f"MTA prediction identical: {(m['pred_ts'] == m['pred_ts_live']).mean():.4%}")
    for short in ("dep", "arr"):
        n_eq = (m[f"off_rec_{short}_n"] == m[f"rec_{short}_n"]).mean()
        mean_eq = np.isclose(m[f"off_rec_{short}_mean"], m[f"rec_{short}_mean"], atol=1e-3, equal_nan=True).mean()
        print(f"recent-error inputs ({short}): count identical {n_eq:.4%}, mean identical {mean_eq:.4%}")
        ok &= n_eq > 0.999 and mean_eq > 0.999
    for target in ("departure", "arrival"):
        diff = (m[f"off_corr_{target}"] - m[f"corr_{target}"]).abs()
        print(f"{target} prediction: max |difference| {diff.max():.4f} s, identical within 0.01 s: "
              f"{(diff < 0.01).mean():.4%}")
        ok &= (diff < 0.01).mean() > 0.999
    print("PARITY OK" if ok else "PARITY MISMATCH")


if __name__ == "__main__":
    main()
