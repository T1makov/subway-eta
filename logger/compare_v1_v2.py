#!/usr/bin/env python3
"""
Compare v1 and v2 predictions for the same moments.

The logger polls v1 and v2 in the same 30-second round, so snapshot files with
the same name (HHMMSS) were fetched at the same moment. For a sample of those
pairs, this script matches every upcoming stop prediction (same trip, same stop)
and reports how much the two feed versions disagree.

Needs:  pip install gtfs-realtime-bindings
Run:    python3 compare_v1_v2.py --data-dir /srv/subway-data --date 2026-11-27 --feed 1234567
"""

from __future__ import annotations

import argparse
import statistics
import sys
from collections import defaultdict
from pathlib import Path

from google.transit import gtfs_realtime_pb2

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pack_days import iter_snapshots  # noqa: E402

HORIZON_BINS = [(0, 2), (2, 5), (5, 10), (10, 20), (20, 60)]  # minutes ahead (per v1)


def day_source(data_dir: Path, version: str, feed: str, date: str) -> Path:
    base = data_dir / "raw" / version / feed
    for cand in (base / f"{date}.tar.xz", base / f"{date}.tar", base / date):
        if cand.exists():
            return cand
    sys.exit(f"no data for {version}/{feed} on {date} under {base}")


def load(path: Path, keep: set[str] | None, every: int) -> dict[str, bytes]:
    out = {}
    for i, (name, raw) in enumerate(iter_snapshots(path)):
        if (keep is None and i % every == 0) or (keep is not None and name in keep):
            out[name] = raw
    return out


def parse(raw: bytes):
    """Return (header_ts, {trip_id: set(stop_ids)}, {(trip_id, stop_id): time}, n_positions)."""
    m = gtfs_realtime_pb2.FeedMessage()
    m.ParseFromString(raw)
    ts = m.header.timestamp
    preds, trips, n_pos = {}, defaultdict(set), 0
    for e in m.entity:
        if e.HasField("vehicle"):
            n_pos += 1
        if not e.HasField("trip_update"):
            continue
        tid = e.trip_update.trip.trip_id
        for u in e.trip_update.stop_time_update:
            t = u.arrival.time or u.departure.time
            if t and t >= ts:  # upcoming stops only
                preds[(tid, u.stop_id)] = t
                trips[tid].add(u.stop_id)
    return ts, trips, preds, n_pos


def pct(n: int, d: int) -> str:
    return f"{100 * n / d:.1f}%" if d else "n/a"


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--data-dir", default="./data", type=Path)
    p.add_argument("--date", required=True, help="UTC date, YYYY-MM-DD (use a packed, full day)")
    p.add_argument("--feed", default="1234567")
    p.add_argument("--every", type=int, default=10, help="use every Nth snapshot (10 = every 5 min)")
    args = p.parse_args()

    v1 = load(day_source(args.data_dir, "v1", args.feed, args.date), None, args.every)
    v2 = load(day_source(args.data_dir, "v2", args.feed, args.date), set(v1), 1)
    names = sorted(set(v1) & set(v2))
    if not names:
        sys.exit("no snapshots with matching times in v1 and v2")

    header_gaps, pos1, pos2 = [], [], []
    trips_both = trips_v1_only = trips_v2_only = 0
    diffs, only_v1, only_v2 = [], 0, 0
    by_bin = defaultdict(list)

    for name in names:
        ts1, trips1, p1, n1 = parse(v1[name])
        ts2, trips2, p2, n2 = parse(v2[name])
        header_gaps.append(ts2 - ts1)
        pos1.append(n1)
        pos2.append(n2)
        trips_both += len(trips1.keys() & trips2.keys())
        trips_v1_only += len(trips1.keys() - trips2.keys())
        trips_v2_only += len(trips2.keys() - trips1.keys())
        for key, t1 in p1.items():
            t2 = p2.get(key)
            if t2 is None:
                only_v1 += 1
                continue
            d = t2 - t1
            diffs.append(d)
            horizon_min = (t1 - ts1) / 60
            for lo, hi in HORIZON_BINS:
                if lo <= horizon_min < hi:
                    by_bin[(lo, hi)].append(d)
                    break
        only_v2 += sum(1 for key in p2 if key not in p1)

    n = len(diffs)
    absd = [abs(d) for d in diffs]
    print(f"v1 vs v2, feed {args.feed}, {args.date} (UTC): {len(names)} matched snapshot pairs\n")
    print("Feed generation time (v2 header - v1 header), seconds:")
    print(f"  median {statistics.median(header_gaps):+.0f}, "
          f"min {min(header_gaps):+d}, max {max(header_gaps):+d}")
    print(f"Train positions per snapshot: v1 {statistics.mean(pos1):.0f}, v2 {statistics.mean(pos2):.0f}")
    print(f"Trips: in both {trips_both}, only v1 {trips_v1_only}, only v2 {trips_v2_only} (summed over snapshots)\n")

    print(f"Upcoming stop predictions matched (same trip + stop): {n}")
    print(f"  only in v1: {only_v1}   only in v2: {only_v2}")
    if not n:
        return
    print(f"  identical:          {pct(sum(d == 0 for d in diffs), n)}")
    print(f"  within 30 s:        {pct(sum(a <= 30 for a in absd), n)}")
    print(f"  within 60 s:        {pct(sum(a <= 60 for a in absd), n)}")
    print(f"  median |v2 - v1|:   {statistics.median(absd):.0f} s")
    print(f"  90th pct |v2 - v1|: {sorted(absd)[int(0.9 * (n - 1))]:.0f} s")
    print(f"  mean v2 - v1:       {statistics.mean(diffs):+.0f} s  (positive = v2 predicts later)\n")

    print("By how far ahead the prediction is (minutes, per v1):")
    print(f"  {'horizon':>9} {'pairs':>9} {'identical':>10} {'median |diff|':>14} {'mean diff':>10}")
    for lo, hi in HORIZON_BINS:
        ds = by_bin.get((lo, hi), [])
        if not ds:
            continue
        print(f"  {f'{lo}-{hi}':>9} {len(ds):>9} {pct(sum(d == 0 for d in ds), len(ds)):>10} "
              f"{statistics.median(abs(d) for d in ds):>12.0f} s {statistics.mean(ds):>+8.0f} s")


if __name__ == "__main__":
    main()
