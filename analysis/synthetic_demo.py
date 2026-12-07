"""Generate synthetic GTFS feeds and exercise parse → join → train → score."""
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
import os
import subprocess
import sys
import tarfile
import tempfile

from google.transit import gtfs_realtime_pb2 as gtfs

ROOT = Path(__file__).resolve().parents[1]


def fixture(path: Path, start: datetime):
    """The past-stop observation appears late, then is revised."""
    with tarfile.open(path, "w:xz") as archive:
        for minute in range(96):
            now = start + timedelta(minutes=minute)
            snap = int(now.timestamp())
            msg = gtfs.FeedMessage()
            msg.header.gtfs_realtime_version = "2.0"
            msg.header.timestamp = snap
            for trip in range(60):
                arrives = 15 + trip
                if not arrives - 12 <= minute <= arrives + 5:
                    continue
                arrival = int(start.timestamp()) + 60 * arrives
                ident = f"{60000 + trip:06d}_fixture"
                update = msg.entity.add(id=f"t{trip}").trip_update
                update.trip.trip_id = ident
                update.trip.start_date = now.strftime("%Y%m%d")
                update.trip.route_id = "1"
                stop = update.stop_time_update.add(stop_id="101N", stop_sequence=4)
                bias = (trip % 5 - 1) * 45
                if minute < arrives + 3:
                    # Keep the forecast in the future until the feed reports a past stop.
                    stop.arrival.time = max(snap + 30, arrival + 45 + bias)
                else:
                    stop.arrival.time = arrival + (65 if minute == arrives + 3 else 45)
                if minute <= arrives:
                    vehicle = msg.entity.add(id=f"v{trip}").vehicle
                    vehicle.trip.CopyFrom(update.trip)
                    vehicle.timestamp = arrival if minute == arrives else snap
                    vehicle.current_stop_sequence = 4 if minute == arrives else 3
                    vehicle.stop_id = "101N" if minute == arrives else "102N"
                    vehicle.current_status = (gtfs.VehiclePosition.STOPPED_AT if minute == arrives
                                              else gtfs.VehiclePosition.IN_TRANSIT_TO)
            blob = msg.SerializeToString()
            entry = tarfile.TarInfo(now.strftime("%H%M%S") + ".pb")
            entry.size = len(blob)
            archive.addfile(entry, BytesIO(blob))


def run(script, *args):
    subprocess.run([sys.executable, str(ROOT / script), *map(str, args)], check=True,
                   env={**os.environ, "OMP_NUM_THREADS": "2"})


def main():
    with tempfile.TemporaryDirectory(prefix="subway-eta-demo-") as folder:
        work = Path(folder)
        for day in (2, 3, 4):
            start = datetime(2026, 12, day, 14, tzinfo=timezone.utc)
            archive = work / f"{start.date()}.tar.xz"
            fixture(archive, start)
            run("ingest/parse_snapshots.py", archive, "--feed", "demo", "--out", work / "parsed")
        run("ingest/build_dataset.py", "--feed", "demo", "--parsed", work / "parsed", "--out", work)
        data = work / "ds_demo.parquet"
        run("models/train_v0.py", "--data", data, "--out", work)
        run("models/evaluate_v0.py", "--data", data, "--out", work, "--no-ablations",
            "--model", work / "v0_departure_model.txt")
        print("\nSynthetic smoke test passed. These numbers are not MTA results.")


if __name__ == "__main__":
    main()
