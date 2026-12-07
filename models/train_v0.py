#!/usr/bin/env python3
"""
Model v0: correct the MTA's predictions with LightGBM, evaluated on held-out days.

Input: data/ds_<feed>.parquet -- one row per (snapshot, trip, upcoming stop)
       with the MTA prediction and the observed arrival/departure (built by
       ingest/build_dataset.py).

Target: (actual time - MTA predicted time), so the model learns a correction
        and its prediction is  MTA prediction + correction.
        --target departure : the event the MTA's times line up with (main comparison)
        --target arrival   : when the train actually stops (what riders care about)

Every feature is something known at the moment of the snapshot:
  horizon_s       how far ahead the MTA prediction is
  stops_away      stops between the train's reported position and this stop
  veh_age_s       how old the train's position report is
  veh_status      STOPPED_AT / INCOMING_AT / IN_TRANSIT_TO / none
  not_started_s   scheduled terminal departure minus now (>0: train hasn't left yet)
  route, direction, stop_id, hour (NY), day of week, holiday
  recent_err_*    MTA's error on recent departures of the same route+direction
                  (only departures that already happened before the snapshot)

Split by New York date: train <= --train-end, validate on --valid-day, test after.

Run:  python3 train_v0.py --data data/ds_v2_1234567.parquet --target departure
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

from asof import rolling_available

HOLIDAYS = {"2026-11-26", "2026-11-27", "2026-12-24", "2026-12-25", "2026-12-31", "2027-01-01"}
BINS = [(0, 120, "0-2"), (120, 300, "2-5"), (300, 600, "5-10"), (600, 1200, "10-20"), (1200, 1801, "20-30")]
CATS = ["route", "stop_id", "veh_status"]


def add_features(df: pd.DataFrame, target_col: str) -> pd.DataFrame:
    ny = pd.to_datetime(df["forecast_seen_ts"], unit="s", utc=True).dt.tz_convert("America/New_York")
    df["hour"] = (ny.dt.hour + ny.dt.minute / 60).astype("float32")
    df["dow"] = ny.dt.day_of_week.astype("int8")
    df["ny_date"] = ny.dt.strftime("%Y-%m-%d").astype("category")
    df["holiday"] = df["ny_date"].isin(HOLIDAYS).astype("int8")
    del ny
    df["stops_away"] = np.where(df["veh_stop_seq"] > 0, df["stop_seq"] - df["veh_stop_seq"], -1).astype("int16")
    df["veh_age_s"] = np.where(df["veh_ts"] > 0, df["snap_ts"] - df["veh_ts"], -1).astype("float32")
    # Scheduled terminal departure, from trip start date + trip_id's start time.
    # Computed once per distinct trip (category), not per row, to save memory.
    cats = df["trip_uid"].cat.categories
    day0 = pd.to_datetime(pd.Series(cats.str[:8]), format="%Y%m%d").dt.tz_localize("America/New_York")
    day0_epoch = (day0 - pd.Timestamp("1970-01-01", tz="UTC")).dt.total_seconds().to_numpy(dtype=np.int64)[df["trip_uid"].cat.codes.to_numpy()]
    start_epoch = day0_epoch + df["trip_start_s"].to_numpy()
    df["not_started_s"] = np.where(df["trip_start_s"] >= 0, start_epoch - df["snap_ts"], np.nan).astype("float32")
    df["target"] = (df[target_col] - df["pred_ts"]).astype("float32")
    return df


def add_recent_errors(df: pd.DataFrame, target_col: str, window_s: int = 900,
                      history: pd.DataFrame | None = None) -> pd.DataFrame:
    """Build features from first-seen labels, not final retrospective revisions."""
    history = df if history is None else history
    departure = target_col == "departed_ts"
    event_col = "first_departed_ts" if departure else "arrived_ts"
    seen_col = "departure_seen_ts" if departure else "arrival_seen_ts"
    known = history.dropna(subset=list({event_col, seen_col, "arrival_seen_ts"}))
    known = known[(known["horizon_s"] >= 300) & (known["horizon_s"] < 600)]
    groups = known.groupby(["route", "direction"], observed=True).indices
    rec_mean = np.full(len(df), np.nan, dtype="float32")
    rec_n = np.zeros(len(df), dtype="int32")
    snap = df["forecast_seen_ts"].to_numpy(dtype=np.int64)
    for key, pos in df.groupby(["route", "direction"], observed=True).indices.items():
        if key not in groups:
            continue
        g = known.iloc[groups[key]]
        event = g[event_col].to_numpy(dtype=np.int64)
        # The dataset only matches stops with a reported arrival, so wait for
        # that report as well as the first usable departure and the forecast.
        ready = np.maximum.reduce([g[c].to_numpy(dtype=np.int64) for c in
                                  (seen_col, "arrival_seen_ts", "forecast_seen_ts")])
        error = event - g["pred_ts"].to_numpy(dtype=np.int64)
        keep = np.abs(error) <= 900
        mean, n = rolling_available(snap[pos], event[keep], ready[keep], error[keep], window_s)
        rec_mean[pos] = mean
        rec_n[pos] = n
    df["recent_err_mean"] = rec_mean
    df["recent_err_n"] = rec_n
    return df


FEATURES = ["horizon_s", "stops_away", "veh_age_s", "veh_status", "not_started_s", "route", "direction",
            "stop_id", "hour", "dow", "holiday", "recent_err_mean", "recent_err_n"]


def bin_label(h):
    for lo, hi, name in BINS:
        if lo <= h < hi:
            return name
    return None


def report(df: pd.DataFrame, cols: dict[str, str]) -> pd.DataFrame:
    df = df.assign(bin=pd.cut(df["horizon_s"], [b[0] for b in BINS] + [BINS[-1][1]], right=False,
                              labels=[b[2] for b in BINS]).astype(str))
    rows = []
    for name, g in list(df.groupby("bin", sort=False, observed=True)) + [("all", df)]:
        row = {"horizon": name, "n": len(g)}
        for label, col in cols.items():
            row[f"MAE {label}"] = np.abs(g[col] - g["target"]).mean()
        rows.append(row)
    order = [b[2] for b in BINS] + ["all"]
    return pd.DataFrame(rows).set_index("horizon").loc[[o for o in order if o in {r["horizon"] for r in rows}]]


def bootstrap_gain(df: pd.DataFrame, a: str, b: str, reps: int = 300, seed: int = 0):
    """MAE(a) - MAE(b) with a 95% CI, resampling whole trips (rows of one trip are correlated)."""
    err_a = np.abs(df[a] - df["target"]).groupby(df["trip_uid"], observed=True).agg(["sum", "count"])
    err_b = np.abs(df[b] - df["target"]).groupby(df["trip_uid"], observed=True).sum()
    sa, cnt, sb = err_a["sum"].to_numpy(), err_a["count"].to_numpy(), err_b.loc[err_a.index].to_numpy()
    rng = np.random.default_rng(seed)
    gains = []
    for _ in range(reps):
        idx = rng.integers(0, len(sa), len(sa))
        gains.append(sa[idx].sum() / cnt[idx].sum() - sb[idx].sum() / cnt[idx].sum())
    point = sa.sum() / cnt.sum() - sb.sum() / cnt.sum()
    return point, np.percentile(gains, 2.5), np.percentile(gains, 97.5)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--target", choices=["departure", "arrival"], default="departure")
    p.add_argument("--train-end", default="2026-12-02")
    p.add_argument("--valid-day", default="2026-12-03")
    p.add_argument("--test-end", default="2026-12-06")
    p.add_argument("--train-sample", type=int, default=2_000_000)
    p.add_argument("--out", type=Path, default=Path("results"))
    args = p.parse_args()

    target_col = "departed_ts" if args.target == "departure" else "arrived_ts"
    cols = ["snap_ts", "forecast_seen_ts", "trip_uid", "route", "direction", "stop_id", "stop_seq", "pred_ts", "veh_ts",
            "veh_status", "veh_stop_seq", "trip_start_s", "horizon_s", target_col,
            "arrived_ts", "arrival_seen_ts", "first_departed_ts", "departure_seen_ts"]
    cols = list(dict.fromkeys(cols))
    df = pd.read_parquet(args.data, columns=cols)
    history = df[["forecast_seen_ts", "route", "direction", "pred_ts", "horizon_s",
                  "arrived_ts", "arrival_seen_ts", "first_departed_ts", "departure_seen_ts"]]
    df = df.dropna(subset=[target_col])
    for c in ("trip_uid", "route", "stop_id"):
        df[c] = df[c].astype("category")
    for c in ("snap_ts", "pred_ts", "veh_ts", target_col, "horizon_s"):
        df[c] = df[c].astype("int64")
    for c in ("direction", "veh_status"):
        df[c] = df[c].astype("int8")
    for c in ("stop_seq", "veh_stop_seq"):
        df[c] = df[c].astype("int16")
    df["trip_start_s"] = df["trip_start_s"].astype("int32")
    df = add_features(df, target_col)
    df = df[df["target"].abs() <= 900].copy()  # drop the 0.2% of rows with |error| > 15 min (label glitches)
    df = add_recent_errors(df, target_col, history=history)
    del history
    df["veh_status"] = df["veh_status"].astype("category")

    dates = df["ny_date"].astype(str)
    train = df[dates <= args.train_end]
    valid = df[dates == args.valid_day].copy()
    test = df[(dates > args.valid_day) & (dates <= args.test_end)].copy()
    del df, dates
    print(f"rows: train {len(train):,} ({train['ny_date'].astype(str).min()}..{args.train_end}), "
          f"valid {len(valid):,} ({args.valid_day}), test {len(test):,} "
          f"({test['ny_date'].astype(str).min()}..{test['ny_date'].astype(str).max()})")

    # Baseline 2: MTA + a fixed correction per horizon bin (median error on the training days).
    edges = [b[0] for b in BINS] + [BINS[-1][1]]
    names = [b[2] for b in BINS]
    tbin = pd.cut(train["horizon_s"], edges, right=False, labels=names)
    bias = train["target"].groupby(tbin, observed=True).median().to_dict()
    for d in (valid, test):
        d["pred_bias"] = pd.cut(d["horizon_s"], edges, right=False, labels=names).map(bias).astype("float32").fillna(0)
        d["pred_mta"] = 0.0

    tr = train.sample(min(args.train_sample, len(train)), random_state=0)
    del train
    model = lgb.LGBMRegressor(objective="l1", n_estimators=2000, learning_rate=0.05, num_leaves=63,
                              min_child_samples=200, subsample=0.8, subsample_freq=1,
                              colsample_bytree=0.9, verbose=-1)
    model.fit(tr[FEATURES], tr["target"], eval_set=[(valid[FEATURES], valid["target"])],
              eval_metric="l1", callbacks=[lgb.early_stopping(100, verbose=False)],
              categorical_feature=CATS)
    print(f"trained {model.best_iteration_} trees (early stopping on {args.valid_day})")
    for d in (valid, test):
        d["pred_model"] = model.predict(d[FEATURES], num_iteration=model.best_iteration_)

    labels = {"MTA": "pred_mta", "MTA+fixed": "pred_bias", "model": "pred_model"}
    print(f"\n=== TEST ({test['ny_date'].astype(str).min()}..{test['ny_date'].astype(str).max()}), target = {args.target}; "
          f"MAE in seconds (lower is better)")
    rep = report(test, labels)
    print(rep.round(1).to_string())
    g1 = bootstrap_gain(test, "pred_mta", "pred_model")
    g2 = bootstrap_gain(test, "pred_bias", "pred_model")
    print(f"\nModel improvement over MTA:        {g1[0]:.1f} s MAE  (95% CI {g1[1]:.1f} to {g1[2]:.1f})")
    print(f"Model improvement over MTA+fixed:  {g2[0]:.1f} s MAE  (95% CI {g2[1]:.1f} to {g2[2]:.1f})")

    imp = pd.Series(model.booster_.feature_importance("gain"), index=FEATURES)
    print("\nfeature importance (share of gain):")
    print((imp / imp.sum()).sort_values(ascending=False).round(3).to_string())

    args.out.mkdir(parents=True, exist_ok=True)
    rep.round(1).to_csv(args.out / f"v0_{args.target}_test_mae.csv")
    json.dump({"target": args.target, "train_end": args.train_end, "valid_day": args.valid_day,
               "test_days": sorted(test["ny_date"].astype(str).unique().tolist()), "trees": model.best_iteration_,
               "gain_vs_mta": g1, "gain_vs_fixed": g2}, open(args.out / f"v0_{args.target}_summary.json", "w"),
              indent=2, default=float)
    model.booster_.save_model(str(args.out / f"v0_{args.target}_model.txt"))


if __name__ == "__main__":
    main()
