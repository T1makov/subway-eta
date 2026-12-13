#!/usr/bin/env python3
"""
Train a model on all available data with the v0 recipe, for the live comparison.

Same features, same as-of recent-error rule and the same LightGBM settings as
train_v0.py. The only differences are the data window and that the final model is
refit on every day:
  1. train on days <= --train-end, early-stop on --valid-day (the most recent day)
     to choose the number of trees;
  2. refit with that many trees on all days through --valid-day.
No test days are held out: the live test (live/score_live.py) is the test.

Features are built one New York day at a time (plus 1 h of earlier history for the
recent-error features), so it runs in a few GB of memory.

Run:  python3 models/train_latest.py --data data/ds_v2_1234567.parquet --target departure \
          --train-end 2026-12-11 --valid-day 2026-12-12 --out results/latest
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from train_v0 import CATS, FEATURES, add_features, add_recent_errors  # noqa: E402

PARAMS = dict(objective="l1", n_estimators=2000, learning_rate=0.05, num_leaves=63, min_child_samples=200,
              subsample=0.8, subsample_freq=1, colsample_bytree=0.9, verbose=-1)   # train_v0.py settings


def ny_midnight(day: str) -> int:
    return int(pd.Timestamp(day, tz="America/New_York").timestamp())


def day_features(data: Path, day: str, tcol: str) -> pd.DataFrame:
    lo, hi = ny_midnight(day) - 3600, ny_midnight(str((pd.Timestamp(day) + pd.Timedelta(days=1)).date()))
    cols = ["snap_ts", "forecast_seen_ts", "trip_uid", "route", "direction", "stop_id", "stop_seq", "pred_ts",
            "veh_ts", "veh_status", "veh_stop_seq", "trip_start_s", "horizon_s", tcol,
            "arrived_ts", "arrival_seen_ts", "first_departed_ts", "departure_seen_ts"]
    df = pd.read_parquet(data, columns=list(dict.fromkeys(cols)),
                         filters=[("forecast_seen_ts", ">=", lo), ("forecast_seen_ts", "<", hi)])
    history = df[["forecast_seen_ts", "route", "direction", "pred_ts", "horizon_s",
                  "arrived_ts", "arrival_seen_ts", "first_departed_ts", "departure_seen_ts"]]
    df = df.dropna(subset=[tcol])
    for c in ("trip_uid", "route", "stop_id"):
        df[c] = df[c].astype("category")
    for c in ("snap_ts", "pred_ts", "veh_ts", tcol, "horizon_s"):
        df[c] = df[c].astype("int64")
    for c in ("direction", "veh_status"):
        df[c] = df[c].astype("int8")
    for c in ("stop_seq", "veh_stop_seq"):
        df[c] = df[c].astype("int16")
    df["trip_start_s"] = df["trip_start_s"].astype("int32")
    df = add_features(df, tcol)
    df = df[df["target"].abs() <= 900].copy()
    df = add_recent_errors(df, tcol, history=history)
    df = df[df["ny_date"].astype(str) == day]
    out = df[FEATURES + ["target"]].copy()
    for c in ("route", "stop_id"):
        out[c] = out[c].astype(str)
    return out


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--target", choices=["departure", "arrival"], default="departure")
    p.add_argument("--first-day", default="2026-11-26")
    p.add_argument("--train-end", required=True)
    p.add_argument("--valid-day", required=True)
    p.add_argument("--train-sample", type=int, default=4_000_000)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    tcol = "departed_ts" if a.target == "departure" else "arrived_ts"

    days = pd.date_range(a.first_day, a.valid_day).strftime("%Y-%m-%d").tolist()
    counts = pd.read_parquet(a.data, columns=["forecast_seen_ts"])["forecast_seen_ts"]
    ny = pd.to_datetime(counts, unit="s", utc=True).dt.tz_convert("America/New_York").dt.strftime("%Y-%m-%d")
    n_train_all = int(ny.isin(days).sum())
    del counts, ny
    frac = min(1.0, a.train_sample / n_train_all)

    train_parts, valid = [], None
    for i, day in enumerate(days):
        d = day_features(a.data, day, tcol)
        if day == a.valid_day:
            valid = d
        else:
            train_parts.append(d.sample(frac=frac, random_state=i))
        print(f"{day}: {len(d):,} rows", flush=True)
    train = pd.concat(train_parts, ignore_index=True)
    for df in (train, valid):
        for c in ("route", "stop_id"):
            df[c] = df[c].astype("category")
        df["veh_status"] = df["veh_status"].astype("category")
    print(f"train sample {len(train):,} rows (fraction {frac:.3f} of each day through {a.train_end}); "
          f"early stopping on {a.valid_day} ({len(valid):,} rows)")

    m1 = lgb.LGBMRegressor(**PARAMS)
    m1.fit(train[FEATURES], train["target"], eval_set=[(valid[FEATURES], valid["target"])], eval_metric="l1",
           callbacks=[lgb.early_stopping(100, verbose=False)], categorical_feature=CATS)
    trees = m1.best_iteration_
    valid_mae = {"MTA": float(valid["target"].abs().mean()),
                 "model": float(np.abs(m1.predict(valid[FEATURES], num_iteration=trees) - valid["target"]).mean())}
    print(f"stage 1: {trees} trees; {a.valid_day} MAE: MTA {valid_mae['MTA']:.1f} s, model {valid_mae['model']:.1f} s "
          f"(used for early stopping, so optimistic)")

    full = pd.concat([train, valid.sample(frac=frac, random_state=len(days))], ignore_index=True)
    for c in ("route", "stop_id"):
        full[c] = full[c].astype(str).astype("category")
    full["veh_status"] = full["veh_status"].astype("int8").astype("category")
    m2 = lgb.LGBMRegressor(**{**PARAMS, "n_estimators": trees})
    m2.fit(full[FEATURES], full["target"], categorical_feature=CATS)
    print(f"stage 2: refit {trees} trees on {len(full):,} rows through {a.valid_day}")

    a.out.mkdir(parents=True, exist_ok=True)
    m2.booster_.save_model(str(a.out / f"v0_{a.target}_model.txt"))
    json.dump({"target": a.target, "recipe": "train_v0 settings, refit on all days", "first_day": a.first_day,
               "train_end": a.train_end, "valid_day": a.valid_day, "trees": trees, "train_rows": len(full),
               "valid_mae_stage1": valid_mae}, open(a.out / f"v0_{a.target}_summary.json", "w"), indent=2)
    print(f"saved {a.out / f'v0_{a.target}_model.txt'}")


if __name__ == "__main__":
    main()
