#!/usr/bin/env python3
"""
Forward test of a frozen model, one New York day at a time (low memory), plus a
stronger baseline: MTA + a fixed correction per (station, horizon bin), learned on the
training days only. Uses the repo's feature code (models/train_v0.py) unchanged.

Scores one day at a time, so it fits in a few GB of memory even with many test days.

Run:  python3 models/forward_eval.py --data data/ds_v2_1234567.parquet --target departure \
          --model results/frozen_asof/v0_departure_model.txt --last-day 2026-12-10 \
          --clean-from 2026-12-07 --out results/forward
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from train_v0 import BINS, FEATURES, add_features, add_recent_errors  # noqa: E402

EDGES = [b[0] for b in BINS] + [BINS[-1][1]]
NAMES = [b[2] for b in BINS]
TOD = [(0, 6, "night 0-6"), (6, 10, "AM peak 6-10"), (10, 16, "midday 10-16"),
       (16, 20, "PM peak 16-20"), (20, 24, "evening 20-24")]


def ny_midnight(day: str) -> int:
    return int(pd.Timestamp(day, tz="America/New_York").timestamp())


def hbin(h):
    return pd.cut(h, EDGES, right=False, labels=NAMES).astype(str)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--target", choices=["departure", "arrival"], default="departure")
    p.add_argument("--model", type=Path, required=True)
    p.add_argument("--train-end", default="2026-12-02")
    p.add_argument("--first-day", default="2026-12-04")
    p.add_argument("--last-day", required=True)
    p.add_argument("--clean-from", help="first day never seen at all during development; "
                                        "reported as a separate aggregate")
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    tcol = "departed_ts" if args.target == "departure" else "arrived_ts"

    # Baselines learned on the training days only.
    cut = ny_midnight(str((pd.Timestamp(args.train_end) + pd.Timedelta(days=1)).date()))
    tr = pd.read_parquet(args.data, columns=["forecast_seen_ts", "stop_id", "pred_ts", "horizon_s", tcol],
                         filters=[("forecast_seen_ts", "<", cut)]).dropna(subset=[tcol])
    tr["target"] = (tr[tcol] - tr["pred_ts"]).astype("float32")
    tr = tr[tr["target"].abs() <= 900]
    tr["bin"] = hbin(tr["horizon_s"])
    off_bin = tr.groupby("bin")["target"].median()
    off_stop = tr.groupby(["stop_id", "bin"])["target"].median()
    n_stop = tr.groupby(["stop_id", "bin"]).size()
    off_stop = off_stop[n_stop >= 50]           # only stations with enough training data
    del tr

    booster = lgb.Booster(model_file=str(args.model))
    cols = ["snap_ts", "forecast_seen_ts", "trip_uid", "route", "direction", "stop_id", "stop_seq", "pred_ts",
            "veh_ts", "veh_status", "veh_stop_seq", "trip_start_s", "horizon_s", tcol,
            "arrived_ts", "arrival_seen_ts", "first_departed_ts", "departure_seen_ts"]
    cols = list(dict.fromkeys(cols))
    keep = ["trip_uid", "route", "direction", "stop_id", "horizon_s", "hour", "ny_date",
            "recent_err_mean", "recent_err_n", "target", "pred_model"]
    parts = []
    for day in pd.date_range(args.first_day, args.last_day).strftime("%Y-%m-%d"):
        lo = ny_midnight(day) - 3600
        hi = ny_midnight(str((pd.Timestamp(day) + pd.Timedelta(days=1)).date()))
        df = pd.read_parquet(args.data, columns=cols, filters=[("forecast_seen_ts", ">=", lo),
                                                               ("forecast_seen_ts", "<", hi)])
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
        del history
        df = df[df["ny_date"].astype(str) == day].copy()
        df["veh_status"] = df["veh_status"].astype("category")
        df["pred_model"] = booster.predict(df[FEATURES]).astype("float32")
        df = df[keep].copy()
        for c in ("trip_uid", "route", "stop_id", "ny_date"):
            df[c] = df[c].astype(str)
        parts.append(df)
        print(f"{day}: {len(df):,} rows", flush=True)
    t = pd.concat(parts, ignore_index=True)
    del parts
    for c in ("trip_uid", "route", "stop_id", "ny_date"):
        t[c] = t[c].astype("category")

    t["bin"] = hbin(t["horizon_s"])
    t["pred_bias"] = t["bin"].map(off_bin).astype("float32").fillna(0)
    idx = pd.MultiIndex.from_arrays([t["stop_id"].astype(str), t["bin"]])
    t["pred_stop"] = pd.Series(off_stop.reindex(idx).to_numpy(), index=t.index).astype("float32")
    t["pred_stop"] = t["pred_stop"].fillna(t["pred_bias"])   # stations without enough data: horizon offset

    err = {"MTA": t["target"].abs(),
           "MTA+offset": (t["pred_bias"] - t["target"]).abs(),
           "MTA+station offset": (t["pred_stop"] - t["target"]).abs(),
           "model": (t["pred_model"] - t["target"]).abs()}

    def table(key: pd.Series, title: str, order=None) -> str:
        g = pd.DataFrame({k: v for k, v in err.items()}).groupby(key, observed=True)
        m = g.mean()
        m.insert(0, "n", g.size())
        m["model vs MTA"] = 1 - m["model"] / m["MTA"]
        m["model vs station offset"] = 1 - m["model"] / m["MTA+station offset"]
        if order:
            m = m.reindex([o for o in order if o in m.index])
        lines = [f"| {title} | n | MTA | MTA+offset | MTA+station offset | model | model vs MTA | model vs station offset |",
                 "|---|---|---|---|---|---|---|---|"]
        for k, r in m.iterrows():
            lines.append(f"| {k} | {int(r['n']):,} | {r['MTA']:.1f} | {r['MTA+offset']:.1f} | "
                         f"{r['MTA+station offset']:.1f} | {r['model']:.1f} | {r['model vs MTA']:.0%} | "
                         f"{r['model vs station offset']:.0%} |")
        return "\n".join(lines)

    out = [f"# Forward test, target = {args.target}",
           f"Frozen model `{args.model.name}` ({booster.num_trees()} trees), trained through {args.train_end}. "
           f"Test days {args.first_day} .. {args.last_day} (New York dates), {len(t):,} predictions. "
           f"Baseline offsets learned on training days only. MAE in seconds.",
           "\n## Per day\n" + table(t["ny_date"].astype(str), "day"),
           table(pd.Series("all test days", index=t.index), "day").split("\n", 2)[2],
           *( [table(pd.Series(np.where(t["ny_date"].astype(str) >= args.clean_from,
                                        f"clean days ({args.clean_from} on)", None), index=t.index)
                     .dropna(), "day").split("\n", 2)[2]] if args.clean_from else [] ),
           "\n## By horizon (minutes ahead)\n" + table(t["bin"], "horizon", NAMES)]
    tod = pd.cut(t["hour"], [a for a, _, _ in TOD] + [24], right=False, labels=[n for _, _, n in TOD]).astype(str)
    out.append("\n## By time of day\n" + table(tod, "time of day", [n for _, _, n in TOD]))
    out.append("\n## By route\n" + table(t["route"].astype(str), "route"))
    rec = t["recent_err_mean"].abs()
    cond = np.where(t["recent_err_n"] == 0, "no recent info",
                    np.where(rec > 120, "disrupted (> 2 min)", np.where(rec > 60, "elevated (1-2 min)", "normal (< 1 min)")))
    out.append("\n## Normal vs disrupted\n" + table(pd.Series(cond, index=t.index), "condition",
                                                    ["normal (< 1 min)", "elevated (1-2 min)", "disrupted (> 2 min)", "no recent info"]))
    e_m, e_s, e_x = err["MTA"], err["MTA+station offset"], err["model"]
    out.append("\n## Rider-level\n"
               f"- Model closer than the MTA on {(e_x < e_m).mean():.0%} of predictions "
               f"(MTA closer on {(e_x > e_m).mean():.0%}).\n"
               f"- Model closer than MTA+station offset on {(e_x < e_s).mean():.0%} of predictions.\n"
               f"- Off by > 2 min: MTA {(e_m > 120).mean():.1%}, station offset {(e_s > 120).mean():.1%}, "
               f"model {(e_x > 120).mean():.1%}.\n"
               f"- Median error: MTA {e_m.median():.0f} s, station offset {e_s.median():.0f} s, model {e_x.median():.0f} s.")
    # Day-level spread: per-day improvement as the honest uncertainty measure
    per_day = pd.DataFrame(err).groupby(t["ny_date"].astype(str), observed=True).mean()
    imp = 1 - per_day["model"] / per_day["MTA"]
    imp_s = 1 - per_day["model"] / per_day["MTA+station offset"]
    out.append(f"- Per-day improvement vs MTA: min {imp.min():.0%}, max {imp.max():.0%}; "
               f"vs station offset: min {imp_s.min():.0%}, max {imp_s.max():.0%}.")
    args.out.mkdir(parents=True, exist_ok=True)
    report = "\n".join(out) + "\n"
    (args.out / f"forward_{args.target}.md").write_text(report)
    pd.DataFrame(err).groupby(t["ny_date"].astype(str)).mean().assign(
        n=t.groupby(t["ny_date"].astype(str)).size()).to_csv(args.out / f"forward_{args.target}_per_day.csv")
    hz = pd.DataFrame(err).groupby(t["bin"]).mean().reindex(NAMES)
    hz.index.name = "horizon"
    hz.insert(0, "n", t.groupby("bin").size().reindex(NAMES))
    hz.loc["all"] = [len(t)] + [v.mean() for v in err.values()]
    hz = hz.round(1)
    hz["n"] = hz["n"].astype(int)
    hz.to_csv(args.out / f"forward_{args.target}_by_horizon.csv")
    print(report)


if __name__ == "__main__":
    main()
