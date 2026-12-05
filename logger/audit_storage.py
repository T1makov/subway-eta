#!/usr/bin/env python3
"""
Audit everything the logger has stored.

For every feed and every finished (packed) day, this:
  - decompresses the whole .tar.xz archive, which verifies its integrity
    (xz checksums every block, so corruption shows up as an error),
  - counts the snapshots and compares them with the number of successful
    downloads recorded in status/<date>.csv,
  - parses a sample of snapshots as GTFS-realtime and checks that each
    feed timestamp is close to the time the snapshot was saved (line feeds
    only: the alerts feed's timestamp changes only when alerts change),
and it reports missing days, leftover unpacked folders from past days,
and half-written temporary files.

Needs:  pip install gtfs-realtime-bindings
Run:    python3 audit_storage.py --data-dir /srv/subway-data
        python3 audit_storage.py --data-dir /srv/subway-data --days 2   (only the last 2 days)
"""

from __future__ import annotations

import argparse
import csv
import gzip
import lzma
import sys
import tarfile
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from google.transit import gtfs_realtime_pb2

SAMPLE_EVERY = 120     # parse 1 snapshot per hour (of 2880 per day)
MAX_STALE_S = 300      # feed timestamp more than 5 min older than save time = stale
MAX_FUTURE_S = 60      # feed timestamp more than 1 min after save time = clock problem


def status_counts(data_dir: Path) -> dict[tuple[str, str, str], int]:
    """(version, feed, day) -> successful downloads, from the logger's status CSVs."""
    counts: dict[tuple[str, str, str], int] = defaultdict(int)
    for path in sorted((data_dir / "status").glob("*.csv")):
        day = path.stem
        with open(path) as f:
            for row in csv.DictReader(f):
                if not row["error"]:
                    counts[(row["version"], row["feed"], day)] += 1
    return counts


def check_snapshot(day: str, name: str, raw: bytes, check_stale: bool = True) -> str | None:
    """Parse one snapshot; return a problem description or None."""
    msg = gtfs_realtime_pb2.FeedMessage()
    try:
        msg.ParseFromString(raw)
    except Exception as e:
        return f"{name}: does not parse ({type(e).__name__})"
    saved = datetime.strptime(f"{day} {name[:6]}", "%Y-%m-%d %H%M%S").replace(tzinfo=timezone.utc)
    age = saved.timestamp() - msg.header.timestamp
    if check_stale and age > MAX_STALE_S:
        return f"{name}: feed timestamp {age / 60:.0f} min older than save time (stale)"
    if age < -MAX_FUTURE_S:
        return f"{name}: feed timestamp {-age:.0f} s after save time"
    return None


def audit_archive(path_str: str) -> dict:
    """Read a whole packed day. Runs in a worker process."""
    path = Path(path_str)
    day = path.name.split(".")[0]
    # The alerts feed's timestamp only changes when the alerts change, so an
    # old timestamp there is normal; staleness is checked for line feeds only.
    check_stale = path.parent.parent.name != "alerts"
    result = {"path": path_str, "day": day, "count": 0, "bytes": 0,
              "sampled": 0, "problems": [], "error": None}
    try:
        # Open the xz layer ourselves so truncation can't go unnoticed: tarfile's
        # streaming reader stops quietly at a cut-off archive, but reading the
        # lzma stream to its end raises EOFError if the end marker is missing.
        raw = lzma.open(path, "rb") if path.name.endswith(".xz") else open(path, "rb")
        with raw, tarfile.open(fileobj=raw, mode="r|") as tar:   # streaming: reads every byte once
            for i, member in enumerate(tar):
                data = tar.extractfile(member).read()
                if member.name.endswith(".gz"):
                    data = gzip.decompress(data)
                result["count"] += 1
                result["bytes"] += len(data)
                if i % SAMPLE_EVERY == 0:
                    result["sampled"] += 1
                    problem = check_snapshot(day, member.name, data, check_stale)
                    if problem:
                        result["problems"].append(problem)
            while raw.read(1 << 20):   # drain to the true end; raises if truncated/corrupt
                pass
    except Exception as e:
        result["error"] = f"{type(e).__name__}: {e}"
    return result


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--data-dir", default="./data", type=Path)
    p.add_argument("--days", type=int, default=0, help="only audit the most recent N packed days (0 = all)")
    p.add_argument("--workers", type=int, default=2)
    args = p.parse_args()

    raw = args.data_dir / "raw"
    today = datetime.now(timezone.utc).date()
    counts = status_counts(args.data_dir)
    issues: list[str] = []

    # Leftovers that should not exist.
    for d in sorted(raw.glob("*/*/????-??-??")):
        if d.is_dir() and d.name < today.isoformat():
            issues.append(f"unpacked folder from a past day (nightly packing missed it): {d}")
    for t in sorted(args.data_dir.rglob("*.tmp")):
        issues.append(f"leftover temporary file: {t}")

    # Collect archives per feed.
    feeds = sorted(p.relative_to(raw) for p in raw.glob("*/*") if p.is_dir())
    jobs: list[tuple[str, str, Path]] = []
    for feed_path in feeds:
        version, feed = feed_path.parts
        archives = sorted((raw / feed_path).glob("????-??-??.tar*"))
        if args.days:
            archives = archives[-args.days:]
        if archives:
            # Missing days between first and last archive.
            first = date.fromisoformat(archives[0].name[:10])
            have = {a.name[:10] for a in archives}
            d = first
            while d < today:
                if d.isoformat() not in have and not (raw / feed_path / d.isoformat()).is_dir():
                    issues.append(f"{version}/{feed}: no data for {d}")
                d += timedelta(days=1)
        jobs += [(version, feed, a) for a in archives]

    print(f"Auditing {len(jobs)} archives with {args.workers} workers "
          f"(this decompresses everything; expect several minutes)...\n", flush=True)
    per_feed = defaultdict(lambda: {"days": 0, "snapshots": 0, "raw_mb": 0.0, "xz_mb": 0.0,
                                     "sampled": 0, "bad": 0, "mismatch": 0})
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        results = pool.map(audit_archive, [str(a) for _, _, a in jobs])
        for (version, feed, archive), r in zip(jobs, results):
            s = per_feed[(version, feed)]
            s["days"] += 1
            s["xz_mb"] += archive.stat().st_size / 1e6
            if r["error"]:
                issues.append(f"{version}/{feed} {r['day']}: ARCHIVE UNREADABLE: {r['error']}")
                s["bad"] += 1
                continue
            s["snapshots"] += r["count"]
            s["raw_mb"] += r["bytes"] / 1e6
            s["sampled"] += r["sampled"]
            s["bad"] += len(r["problems"])
            issues += [f"{version}/{feed} {r['day']}: {prob}" for prob in r["problems"][:3]]
            expected = counts.get((version, feed, r["day"]))
            if expected is not None and expected != r["count"]:
                s["mismatch"] += 1
                issues.append(f"{version}/{feed} {r['day']}: {r['count']} snapshots stored, "
                              f"but the logger recorded {expected} successful downloads")

    print(f"{'feed':<16}{'days':>5}{'snapshots':>11}{'raw GB':>8}{'stored MB':>10}"
          f"{'sampled':>9}{'bad':>5}{'count mismatch':>16}")
    for (version, feed), s in sorted(per_feed.items()):
        print(f"{version + '/' + feed:<16}{s['days']:>5}{s['snapshots']:>11}{s['raw_mb'] / 1e3:>8.1f}"
              f"{s['xz_mb']:>10.1f}{s['sampled']:>9}{s['bad']:>5}{s['mismatch']:>16}")
    total_raw = sum(s["raw_mb"] for s in per_feed.values()) / 1e3
    total_xz = sum(s["xz_mb"] for s in per_feed.values())
    print(f"\nTotal: {total_raw:.1f} GB of snapshots stored in {total_xz:.0f} MB")

    if issues:
        print(f"\n{len(issues)} issue(s):")
        for i in issues[:50]:
            print("  -", i)
        if len(issues) > 50:
            print(f"  ... and {len(issues) - 50} more")
        print("\nSTATUS: PROBLEMS FOUND")
        return 1
    print("\nSTATUS: ALL STORED DATA OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
