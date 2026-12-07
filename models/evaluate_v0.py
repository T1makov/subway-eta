#!/usr/bin/env python3
"""
Deeper evaluation of model v0 on the held-out test days.

Trains the same model as train_v0.py (same features, same date split), then breaks
the test results down and runs ablations:

  - per test day, by time of day, by route, by direction
  - "disrupted" vs normal conditions (the line's recent MTA errors are large)
  - win rate: how often the model is closer than the MTA on a single prediction
  - big misses: share of predictions off by more than 2 minutes
  - ablations: retrain without stop_id, and without the recent-error features,
    to measure how much each input actually contributes

Writes results/v0_evaluation_<target>.md and prints the same report.

Run:  python3 evaluate_v0.py --data data/ds_v2_1234567.parquet --target departure \
          --model results/frozen/v0_departure_model.txt
      --model scores that exact saved model (use the frozen one for reported numbers);
      without it, a model is trained fresh. Add --no-ablations to skip the extra trainings.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from train_v0 import BINS, CATS, FEATURES, add_features, add_recent_errors, bootstrap_gain  # noqa: E402

TOD = [(0, 6, "night 0-6"), (6, 10, "AM peak 6-10"), (10, 16, "midday 10-16"),
       (16, 20, "PM peak 16-20"), (20, 24, "evening 20-24")]


def load(path: Path, target: str, train_end: str, valid_day: str, test_end: str):
    target_col = "departed_ts" if target == "departure" else "arrived_ts"
    cols = ["snap_ts", "forecast_seen_ts", "trip_uid", "route", "direction", "stop_id", "stop_seq", "pred_ts", "veh_ts",
            "veh_status", "veh_stop_seq", "trip_start_s", "horizon_s", target_col,
            "arrived_ts", "arrival_seen_ts", "first_departed_ts", "departure_seen_ts"]
    cols = list(dict.fromkeys(cols))
    df = pd.read_parquet(path, columns=cols)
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
    df = df[df["target"].abs() <= 900].copy()
    df = add_recent_errors(df, target_col, history=history)
    del history
    df["veh_status"] = df["veh_status"].astype("category")
    dates = df["ny_date"].astype(str)
    train = df[dates <= train_end]
    valid = df[dates == valid_day].copy()
    test = df[(dates > valid_day) & (dates <= test_end)].copy()
    return train, valid, test


def fit(train, valid, features, sample=2_000_000, seed=0):
    tr = train.sample(min(sample, len(train)), random_state=seed)
    cats = [c for c in CATS if c in features]
    model = lgb.LGBMRegressor(objective="l1", n_estimators=2000, learning_rate=0.05, num_leaves=63,
                              min_child_samples=200, subsample=0.8, subsample_freq=1,
                              colsample_bytree=0.9, verbose=-1, random_state=seed)
    model.fit(tr[features], tr["target"], eval_set=[(valid[features], valid["target"])],
              eval_metric="l1", callbacks=[lgb.early_stopping(100, verbose=False)],
              categorical_feature=cats)
    return model


def slice_table(test: pd.DataFrame, key: pd.Series, title: str, order=None) -> str:
    rows = []
    for k, g in test.groupby(key, observed=True, sort=True):
        e_mta = g["target"].abs()
        e_fix = (g["pred_bias"] - g["target"]).abs()
        e_mod = (g["pred_model"] - g["target"]).abs()
        rows.append({title: k, "n": len(g), "MTA": e_mta.mean(), "MTA+fixed": e_fix.mean(),
                     "model": e_mod.mean(), "improvement vs MTA": 1 - e_mod.mean() / e_mta.mean()})
    t = pd.DataFrame(rows)
    if order:
        t[title] = pd.Categorical(t[title], order, ordered=True)
        t = t.sort_values(title)
    return to_md(t, {"MTA": "{:.1f}", "MTA+fixed": "{:.1f}", "model": "{:.1f}",
                     "improvement vs MTA": "{:.0%}", "n": "{:,}"})


def to_md(t: pd.DataFrame, fmt: dict) -> str:
    cols = list(t.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for _, r in t.iterrows():
        cells = [fmt[c].format(r[c]) if c in fmt else str(r[c]) for c in cols]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--target", choices=["departure", "arrival"], default="departure")
    p.add_argument("--train-end", default="2026-12-02")
    p.add_argument("--valid-day", default="2026-12-03")
    p.add_argument("--test-end", default="2026-12-06")
    p.add_argument("--model", type=Path, help="score this saved model instead of training one")
    p.add_argument("--no-ablations", action="store_true")
    p.add_argument("--out", type=Path, default=Path("results"))
    args = p.parse_args()

    train, valid, test = load(args.data, args.target, args.train_end, args.valid_day, args.test_end)
    days = sorted(test["ny_date"].astype(str).unique())
    out = [f"# Model v0 evaluation, target = {args.target}",
           f"Train: through {args.train_end} ({len(train):,} rows). Early stopping on {args.valid_day}. "
           f"Test: {', '.join(days)} ({len(test):,} rows, never seen in training). MAE in seconds; "
           f"lower is better."]

    edges = [b[0] for b in BINS] + [BINS[-1][1]]
    names = [b[2] for b in BINS]
    bias = train["target"].groupby(pd.cut(train["horizon_s"], edges, right=False, labels=names),
                                   observed=True).median().to_dict()
    test["pred_bias"] = pd.cut(test["horizon_s"], edges, right=False, labels=names).map(bias).astype("float32").fillna(0)

    if args.model:
        booster = lgb.Booster(model_file=str(args.model))
        test["pred_model"] = booster.predict(test[FEATURES])
        out.append(f"Model: frozen file `{args.model.name}` ({booster.num_trees()} trees), "
                   f"trained once on the training days and not changed since.")
    else:
        model = fit(train, valid, FEATURES)
        test["pred_model"] = model.predict(test[FEATURES], num_iteration=model.best_iteration_)
        out.append(f"Model: trained fresh, {model.best_iteration_} trees.")
    test["pred_mta"] = 0.0

    # Overall + per day + per horizon
    day_key = test["ny_date"].astype(str)
    allrow = pd.Series("all test days", index=test.index)
    out.append("\n## Per test day\n" + slice_table(test, day_key, "day") + "\n"
               + slice_table(test, allrow, "day").split("\n", 2)[2])
    ny = pd.to_datetime(test["forecast_seen_ts"], unit="s", utc=True).dt.tz_convert("America/New_York")
    out.append("\n## Coverage by prediction date (New York local time)")
    for day in days:
        stamps = ny[day_key == day]
        out.append(f"- {day}: {stamps.min():%H:%M:%S}–{stamps.max():%H:%M:%S}; "
                   f"{stamps.dt.hour.nunique()} distinct hours with scored forecasts.")

    hb = pd.cut(test["horizon_s"], edges, right=False, labels=names).astype(str)
    out.append("\n## By prediction horizon (minutes ahead)\n" + slice_table(test, hb, "horizon", names))

    # Time of day
    tod = pd.cut(test["hour"], [a for a, _, _ in TOD] + [24], right=False, labels=[n for _, _, n in TOD]).astype(str)
    out.append("\n## By time of day (New York)\n" + slice_table(test, tod, "time of day", [n for _, _, n in TOD]))

    # Route, direction
    out.append("\n## By route\n" + slice_table(test, test["route"].astype(str), "route"))
    dirn = test["direction"].map({0: "0 (northbound)", 1: "1 (southbound)"}).fillna("other")
    out.append("\n## By direction\n" + slice_table(test, dirn, "direction"))

    # Disruption: the line's recent MTA errors are large in magnitude
    rec = test["recent_err_mean"].abs()
    cond = np.where(test["recent_err_n"] == 0, "no recent info",
                    np.where(rec > 120, "high recent bias (> 2 min)",
                             np.where(rec > 60, "elevated (1-2 min)", "normal (< 1 min)")))
    out.append("\n## By recent forecast bias\n"
               "Condition = magnitude of recent MTA forecast bias on this route/direction before "
               "the prediction (known at prediction time).\n"
               + slice_table(test, pd.Series(cond, index=test.index), "condition",
                             ["normal (< 1 min)", "elevated (1-2 min)", "high recent bias (> 2 min)",
                              "no recent info"]))

    # When the MTA was badly wrong (uses the outcome; descriptive only)
    bad = np.where(test["target"].abs() > 180, "MTA off by > 3 min", "MTA off by <= 3 min")
    out.append("\n## When the MTA was badly wrong (after the fact)\n"
               + slice_table(test, pd.Series(bad, index=test.index), "MTA outcome"))

    # Rider-level measures
    e_mta = test["target"].abs()
    e_mod = (test["pred_model"] - test["target"]).abs()
    win = (e_mod < e_mta).mean()
    lose = (e_mod > e_mta).mean()
    tie = (e_mod == e_mta).mean()
    out.append("\n## Rider-level measures\n"
               f"- Model closer than the MTA on **{win:.0%}** of individual predictions; "
               f"MTA closer on {lose:.0%}; tied on {tie:.0%}.\n"
               f"- Off by more than 2 minutes: MTA **{(e_mta > 120).mean():.1%}**, model **{(e_mod > 120).mean():.1%}**.\n"
               f"- Off by more than 5 minutes: MTA {(e_mta > 300).mean():.2%}, model {(e_mod > 300).mean():.2%}.\n"
               f"- Median error: MTA {e_mta.median():.0f} s, model {e_mod.median():.0f} s.")
    g = bootstrap_gain(test, "pred_mta", "pred_model")
    out.append(f"- Overall improvement over MTA: {g[0]:.1f} s MAE (95% CI {g[1]:.1f} to {g[2]:.1f}, "
               f"resampling trips; does not capture day-to-day variation).")

    # Ablations
    if not args.no_ablations:
        rows = [{"variant": "full model (as reported above)", "test MAE": e_mod.mean()}]
        variants = {
            "without stop_id": [f for f in FEATURES if f != "stop_id"],
            "without recent errors": [f for f in FEATURES if not f.startswith("recent_err")],
            "without train position (stops_away, veh_age_s, veh_status)":
                [f for f in FEATURES if f not in ("stops_away", "veh_age_s", "veh_status")],
        }
        for name, feats in variants.items():
            m = fit(train, valid, feats)
            mae = (m.predict(test[feats], num_iteration=m.best_iteration_) - test["target"]).abs().mean()
            rows.append({"variant": name, "test MAE": mae})
            print(f"ablation done: {name}: {mae:.1f}", flush=True)
        rows.append({"variant": "MTA alone", "test MAE": e_mta.mean()})
        t = pd.DataFrame(rows)
        t["vs full model"] = t["test MAE"] - t.loc[0, "test MAE"]
        out.append("\n## Ablations: what each input contributes\n"
                   "Each variant is retrained from scratch without the listed inputs. "
                   "A big increase in error means that input matters.\n"
                   + to_md(t, {"test MAE": "{:.1f}", "vs full model": "{:+.1f}"}))

    report = "\n".join(out) + "\n"
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"v0_evaluation_{args.target}.md").write_text(report)
    print(report)


if __name__ == "__main__":
    main()
