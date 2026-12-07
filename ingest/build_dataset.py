#!/usr/bin/env python3
"""
Join parsed predictions with observed arrivals into one modeling dataset.

Reads   data/parsed/predictions_<feed>_*.parquet and arrivals_<feed>_*.parquet
Writes  data/ds_<feed>.parquet: one row per (snapshot, trip, upcoming stop) whose
        train was later observed at that stop, with:
          horizon_s  how far ahead the MTA predicted (pred_ts - snap_ts)
          arrived_ts / departed_ts  observed arrival and departure
        Rows where the train had already arrived by the snapshot are dropped.

Arrivals are merged across day files first, because trips running across
midnight UTC show up in two files.

Run:  python3 build_dataset.py --feed v2_1234567
"""

from __future__ import annotations

import argparse
from pathlib import Path

import duckdb


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--feed", default="v2_1234567")
    p.add_argument("--parsed", type=Path, default=Path("data/parsed"))
    p.add_argument("--out", type=Path, default=Path("data"))
    args = p.parse_args()

    con = duckdb.connect()
    con.execute(f"""
        CREATE TABLE arr AS
        SELECT trip_uid, stop_id, arg_min(arrived_ts, arrival_seen_ts) AS arrived_ts, max(departed_ts) AS departed_ts,
               min(arrival_seen_ts) AS arrival_seen_ts,
               arg_min(first_departed_ts, departure_seen_ts) AS first_departed_ts,
               min(departure_seen_ts) AS departure_seen_ts
        FROM read_parquet('{args.parsed}/arrivals_{args.feed}_*.parquet')
        GROUP BY 1, 2
    """)
    out = args.out / f"ds_{args.feed}.parquet"
    con.execute(f"""
        COPY (
            SELECT p.*, a.arrived_ts, a.departed_ts, a.arrival_seen_ts,
                   a.first_departed_ts, a.departure_seen_ts, p.pred_ts - p.snap_ts AS horizon_s
            FROM read_parquet('{args.parsed}/predictions_{args.feed}_*.parquet') p
            JOIN arr a USING (trip_uid, stop_id)
            WHERE a.arrived_ts IS NOT NULL AND a.arrived_ts > p.snap_ts
        ) TO '{out}'
    """)
    n_pred = con.execute(f"SELECT count(*) FROM read_parquet('{args.parsed}/predictions_{args.feed}_*.parquet')").fetchone()[0]
    n_ds = con.execute(f"SELECT count(*) FROM '{out}'").fetchone()[0]
    stats = con.execute("""SELECT count(*), quantile_cont(departed_ts - arrived_ts, 0.5) FROM arr
                           WHERE arrived_ts IS NOT NULL AND departed_ts IS NOT NULL""").fetchone()
    print(f"{n_ds:,} of {n_pred:,} prediction rows matched to a later observed arrival ({n_ds / n_pred:.0%})")
    print(f"{stats[0]:,} trip-stops with both arrival and departure; median dwell {stats[1]:.0f} s")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
