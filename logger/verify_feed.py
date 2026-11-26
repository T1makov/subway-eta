#!/usr/bin/env python3
"""
Day-one sanity check: open the most recent snapshot of a feed and confirm
it contains what the project needs.

Checks:
  - the feed parses and its header timestamp is recent
  - how many trips have predictions, and how many trains report positions
  - whether stop updates include stops already passed (expected in v2)
  - whether stop_sequence is set (expected in v2)
  - an example: one train's upcoming stops at a station of interest

Needs:  pip install gtfs-realtime-bindings
Run:    python3 verify_feed.py --data-dir /srv/subway-data --version v2 --feed 1234567
"""

from __future__ import annotations

import argparse
import gzip
import sys
from datetime import datetime, timezone
from pathlib import Path

from google.transit import gtfs_realtime_pb2


def latest_snapshot(feed_dir: Path) -> Path:
    files = sorted(feed_dir.glob("*/*.pb.gz"))
    if not files:
        sys.exit(f"no unpacked snapshots under {feed_dir}")
    return files[-1]


def fmt(ts: int) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%H:%M:%S UTC")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--data-dir", default="./data", type=Path)
    p.add_argument("--version", default="v2")
    p.add_argument("--feed", default="1234567")
    p.add_argument("--stop", default="117S", help="stop_id to show (117S = 116 St-Columbia, downtown)")
    args = p.parse_args()

    path = latest_snapshot(args.data_dir / "raw" / args.version / args.feed)
    msg = gtfs_realtime_pb2.FeedMessage()
    msg.ParseFromString(gzip.decompress(path.read_bytes()))

    header_ts = msg.header.timestamp
    age = datetime.now(timezone.utc).timestamp() - header_ts
    print(f"file: {path}")
    print(f"gtfs_realtime_version: {msg.header.gtfs_realtime_version}")
    print(f"feed timestamp: {fmt(header_ts)} ({age:.0f}s old when checked)")

    trips = [e.trip_update for e in msg.entity if e.HasField("trip_update")]
    vehicles = [e.vehicle for e in msg.entity if e.HasField("vehicle")]
    n_updates = sum(len(t.stop_time_update) for t in trips)
    past = sum(1 for t in trips for u in t.stop_time_update
               if (u.arrival.time or u.departure.time) and (u.arrival.time or u.departure.time) < header_ts - 60)
    with_seq = sum(1 for t in trips for u in t.stop_time_update if u.HasField("stop_sequence"))

    print(f"\ntrips with predictions: {len(trips)}")
    print(f"train position reports: {len(vehicles)}")
    print(f"stop updates: {n_updates}")
    print(f"  of which already in the past (>60s): {past}  "
          f"{'<- past stops present' if past else '<- no past stops'}")
    print(f"  with stop_sequence set: {with_seq}")

    statuses = {}
    for v in vehicles:
        name = gtfs_realtime_pb2.VehiclePosition.VehicleStopStatus.Name(v.current_status)
        statuses[name] = statuses.get(name, 0) + 1
    print(f"position statuses: {statuses}")

    print(f"\nnext predicted arrivals at stop {args.stop}:")
    rows = []
    for t in trips:
        for u in t.stop_time_update:
            if u.stop_id == args.stop:
                ts = u.arrival.time or u.departure.time
                if ts >= header_ts:
                    rows.append((ts, t.trip.route_id, t.trip.trip_id))
    for ts, route, trip_id in sorted(rows)[:5]:
        print(f"  {route:>3}  {fmt(ts)}  (in {(ts - header_ts) / 60:.1f} min)  trip {trip_id}")
    if not rows:
        print("  none found -- check the stop_id against stops.txt in the static schedule")


if __name__ == "__main__":
    main()
