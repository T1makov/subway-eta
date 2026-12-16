#!/usr/bin/env python3
"""
Grade the live shadow-test predictions against what the trains actually did.

Inputs
  data/live/*.csv.gz               predictions written on the server by live_predict.py
                                   (copy them with ./fetch_data.sh --all)
  data/parsed_asof/arrivals_v2_1234567_*.parquet
                                   observed arrivals/departures, from ./run_v0.sh (parse step)

Scoring follows the offline evaluation: a prediction counts if the train later
reached that stop, the horizon is at most 30 min and the label error is within
15 min (the same 0.2% label-glitch cutoff; the report also gives MAE without it).
Every counted row must have been written to disk before the train arrived; the
report shows how many satisfy that, and rows that don't are excluded.

Run:  python3 live/score_live.py --live data/live --parsed data/parsed_asof --out results/live
"""
from __future__ import annotations

import argparse
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

BINS = [0, 120, 300, 600, 1200, 1801]
NAMES = ["0-2", "2-5", "5-10", "10-20", "20-30"]


def bootstrap_diff(err_a: pd.Series, err_b: pd.Series, trips: pd.Series, reps: int = 300, seed: int = 0):
    """MAE(a) - MAE(b) with a 95% CI, resampling whole trips."""
    g = pd.DataFrame({"a": err_a, "b": err_b, "t": trips}).groupby("t", observed=True)
    sa, sb, n = g["a"].sum().to_numpy(), g["b"].sum().to_numpy(), g.size().to_numpy()
    rng = np.random.default_rng(seed)
    d = [(sa[i].sum() - sb[i].sum()) / n[i].sum() for i in (rng.integers(0, len(n), len(n)) for _ in range(reps))]
    return (sa.sum() - sb.sum()) / n.sum(), np.percentile(d, 2.5), np.percentile(d, 97.5)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--live", type=Path, default=Path("data/live"))
    p.add_argument("--parsed", type=Path, default=Path("data/parsed_asof"))
    p.add_argument("--feed", default="v2_1234567")
    p.add_argument("--out", type=Path, default=Path("results/live"))
    a = p.parse_args()

    files = sorted(a.live.glob("*.csv.gz"))
    if not files:
        raise SystemExit(f"no live prediction files in {a.live}")
    con = duckdb.connect()
    con.execute(f"""CREATE VIEW live AS SELECT * FROM read_csv({[str(f) for f in files]}, union_by_name=true,
                    header=true, types={{'trip_uid': 'VARCHAR', 'route': 'VARCHAR', 'stop_id': 'VARCHAR'}})""")
    cols = [r[0] for r in con.execute("DESCRIBE live").fetchall()]
    variants = sorted({c.split("__", 1)[1] for c in cols if c.startswith("corr_departure__")})
    con.execute(f"""
        CREATE VIEW arr AS
        SELECT trip_uid, stop_id, arg_min(arrived_ts, arrival_seen_ts) AS arrived_ts, max(departed_ts) AS departed_ts
        FROM read_parquet('{a.parsed}/arrivals_{a.feed}_*.parquet') GROUP BY 1, 2""")
    last_seen = con.execute(f"SELECT max(arrival_seen_ts) FROM read_parquet('{a.parsed}/arrivals_{a.feed}_*.parquet')"
                            ).fetchone()[0]
    corr = ", ".join(f'l."corr_{t}__{v}"' for t in ("departure", "arrival") for v in variants)
    # Joined in DuckDB and returned slim (numbers + a trip hash), so millions of rows fit in memory.
    df = con.execute(f"""
        SELECT hash(l.trip_uid) AS trip, l.forecast_seen_ts, l.horizon_s, l.pred_ts, l.written_ts,
               a.arrived_ts, a.departed_ts, {corr}
        FROM live l JOIN arr a USING (trip_uid, stop_id)
        WHERE a.arrived_ts IS NOT NULL AND a.arrived_ts > l.snap_ts AND l.horizon_s <= 1800
          AND l.forecast_seen_ts <= {last_seen - 2700}
          -- rows every variant predicted
          AND {" AND ".join(f'l."corr_departure__{v}" IS NOT NULL' for v in variants)}
    """).df()
    df = df.rename(columns={"trip": "trip_uid"})
    ny = pd.to_datetime(df["forecast_seen_ts"], unit="s", utc=True).dt.tz_convert("America/New_York")
    df["ny_date"] = ny.dt.strftime("%Y-%m-%d")
    df["bin"] = pd.cut(df["horizon_s"], BINS, right=False, labels=NAMES).astype(str)
    del ny

    fmt = lambda t: pd.Timestamp(t, unit="s", tz="UTC").tz_convert("America/New_York").strftime("%a %b %d %H:%M")
    lines = ["# Live shadow test", "",
             f"Predictions written on the server in real time ({len(files)} file(s)); variants: "
             + ", ".join(f"`{v}`" for v in variants) + ". MAE in seconds.",
             f"Scored window (New York time): {fmt(df['forecast_seen_ts'].min())} to "
             f"{fmt(df['forecast_seen_ts'].max())}; later predictions wait for their trains to be observed.", ""]
    for target, tcol in (("departure", "departed_ts"), ("arrival", "arrived_ts")):
        t = df.dropna(subset=[tcol]).copy()
        before = (t["written_ts"] < t["arrived_ts"]).mean()
        t = t[t["written_ts"] < t["arrived_ts"]]
        t["target"] = t[tcol] - t["pred_ts"]
        all_rows = t
        t = t[t["target"].abs() <= 900]
        err = {"MTA": t["target"].abs()}
        for v in variants:
            err[v] = (t[f"corr_{target}__{v}"] - t["target"]).abs()
        e = pd.DataFrame(err)
        lines += [f"## {target.capitalize()}", "",
                  f"{len(t):,} predictions from {t['ny_date'].min()} to {t['ny_date'].max()} (New York dates); "
                  f"{before:.2%} of matched predictions were on disk before the train arrived (the rest are "
                  f"excluded).", ""]

        def table(key: pd.Series, title: str, order=None) -> list[str]:
            g = e.groupby(key)
            m, n = g.mean(), g.size()
            m.loc["all"] = e.mean()
            n.loc["all"] = len(e)
            idx = (order or sorted(set(key))) + ["all"]
            hdr = f"| {title} | n | " + " | ".join(e.columns) + " |"
            out = [hdr, "|" + "---|" * (len(e.columns) + 2)]
            for k in idx:
                if k in m.index:
                    out.append(f"| {k} | {int(n[k]):,} | " + " | ".join(f"{m.loc[k, c]:.1f}" for c in e.columns) + " |")
            return out + [""]

        lines += table(t["ny_date"], "date") + table(t["bin"], "horizon (min)", NAMES)
        for v in variants:
            d = bootstrap_diff(e["MTA"], e[v], t["trip_uid"])
            lines.append(f"- `{v}` vs MTA: {d[0]:.1f} s lower MAE (95% CI {d[1]:.1f} to {d[2]:.1f}), "
                         f"{1 - e[v].mean() / e['MTA'].mean():.1%} better.")
        for i, v1 in enumerate(variants):
            for v2 in variants[i + 1:]:
                d = bootstrap_diff(e[v1], e[v2], t["trip_uid"])
                better = v2 if d[0] > 0 else v1
                lines.append(f"- `{v1}` minus `{v2}`: {d[0]:+.1f} s MAE (95% CI {d[1]:+.1f} to {d[2]:+.1f}); "
                             f"lower is `{better}`" + ("" if d[1] * d[2] > 0 else " (not significant)") + ".")
        no_cut = {"MTA": all_rows["target"].abs().mean()} | {
            v: (all_rows[f"corr_{target}__{v}"] - all_rows["target"]).abs().mean() for v in variants}
        lines += ["", "Without the 15-minute label cutoff: " +
                  ", ".join(f"{k} {val:.1f} s" for k, val in no_cut.items()) + ".", ""]

    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "live_report.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
