#!/usr/bin/env python3
"""
Daily health report for the subway logger.

Reads status/<date>.csv and prints, per feed: how many polls succeeded,
the longest gap between successful snapshots, and data volume. Exits with
code 1 if any feed is below the success threshold, so it can drive alerts.

Run:  python3 healthcheck.py --data-dir /srv/subway-data            (yesterday, UTC)
      python3 healthcheck.py --data-dir /srv/subway-data --date today
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

POLLS_PER_DAY = 24 * 60 * 60 // 30  # 2880
THRESHOLD = 0.95
# Feeds polled less often than every 30 s (must match FEED_POLL_SECONDS in logger.py).
POLL_EVERY_N = {("alerts", "subway"): 10}  # every 300 s


def parse_date(s: str) -> str:
    today = datetime.now(timezone.utc).date()
    if s == "today":
        return today.isoformat()
    if s == "yesterday":
        return (today - timedelta(days=1)).isoformat()
    return s


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--data-dir", default="./data", type=Path)
    p.add_argument("--date", default="yesterday", help="YYYY-MM-DD, 'today' or 'yesterday' (UTC)")
    args = p.parse_args()

    day = parse_date(args.date)
    path = args.data_dir / "status" / f"{day}.csv"
    if not path.exists():
        print(f"NO STATUS FILE for {day} ({path}) -- was the logger running?")
        return 1

    stats = defaultdict(lambda: {"polls": 0, "ok": 0, "bytes": 0, "times": [], "errors": defaultdict(int)})
    with open(path) as f:
        for row in csv.DictReader(f):
            s = stats[(row["version"], row["feed"])]
            s["polls"] += 1
            if not row["error"]:
                s["ok"] += 1
                s["bytes"] += int(row["bytes"] or 0)
                s["times"].append(datetime.strptime(row["poll_utc"], "%Y-%m-%dT%H:%M:%SZ"))
            else:
                s["errors"][row["error"][:60]] += 1

    # For today, compare against polls since the first poll of the day
    # (so the day the logger is started isn't flagged); for past days,
    # against a full day.
    if day == datetime.now(timezone.utc).date().isoformat():
        first = min(t for s in stats.values() for t in s["times"]) if any(
            s["times"] for s in stats.values()) else datetime.now(timezone.utc).replace(tzinfo=None)
        elapsed = (datetime.now(timezone.utc).replace(tzinfo=None) - first).total_seconds()
        expected = max(1, int(elapsed // 30) + 1)
    else:
        expected = POLLS_PER_DAY

    print(f"Health report for {day} (UTC), expected ~{expected} polls per feed\n")
    print(f"{'feed':<16}{'ok':>7}{'rate':>8}{'longest gap':>14}{'raw MB':>9}  top error")
    bad = False
    for (version, feed), s in sorted(stats.items()):
        feed_expected = max(1, expected // POLL_EVERY_N.get((version, feed), 1))
        rate = s["ok"] / max(feed_expected, s["polls"])
        times = sorted(s["times"])
        gaps = [(b - a).total_seconds() for a, b in zip(times, times[1:])]
        longest = f"{max(gaps) / 60:.1f} min" if gaps else "n/a"
        top_err = max(s["errors"].items(), key=lambda kv: kv[1])[0] if s["errors"] else ""
        flag = "" if rate >= THRESHOLD else "  <-- LOW"
        bad |= rate < THRESHOLD
        print(f"{version + '/' + feed:<16}{s['ok']:>7}{rate:>8.1%}{longest:>14}"
              f"{s['bytes'] / 1e6:>9.1f}  {top_err}{flag}")

    total_mb = sum(s["bytes"] for s in stats.values()) / 1e6
    print(f"\nTotal raw (uncompressed) data: {total_mb:.0f} MB")
    print("STATUS:", "PROBLEMS FOUND" if bad else "OK")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
