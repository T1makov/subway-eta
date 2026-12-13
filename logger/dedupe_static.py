#!/usr/bin/env python3
"""
Remove hourly copies of the static schedule whose contents didn't change.

Before the fix in logger.py, the logger saved gtfs_supplemented.zip every hour:
the MTA rebuilds the zip hourly with new file timestamps, so the zip's bytes
changed even when the schedule inside did not. This keeps the first copy of
every distinct schedule (in time order) and lists or deletes the rest.

Dry run (default) only reports.  Run:
    python3 dedupe_static.py --static-dir /srv/subway-data/static
    python3 dedupe_static.py --static-dir /srv/subway-data/static --delete
"""
from __future__ import annotations

import argparse
import hashlib
import zipfile
from pathlib import Path


def schedule_digest(path: Path) -> str:
    """Same hash as logger.schedule_digest: the files inside the zip, not the zip."""
    h = hashlib.sha256()
    with zipfile.ZipFile(path) as z:
        for name in sorted(z.namelist()):
            h.update(name.encode() + b"\0")
            with z.open(name) as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
            h.update(b"\0")
    return h.hexdigest()


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--static-dir", type=Path, required=True)
    p.add_argument("--delete", action="store_true", help="actually delete duplicates")
    a = p.parse_args()

    files = sorted(a.static_dir.glob("gtfs_supplemented_*.zip"))  # names sort by time
    prev, keep, dupes = None, [], []
    for i, f in enumerate(files, 1):
        d = schedule_digest(f)
        (dupes if d == prev else keep).append(f)
        prev = d
        if i % 50 == 0:
            print(f"  checked {i}/{len(files)}", flush=True)

    gb = lambda fs: sum(f.stat().st_size for f in fs) / 1e9
    print(f"{len(files)} copies: {len(keep)} distinct schedules ({gb(keep):.2f} GB), "
          f"{len(dupes)} duplicates ({gb(dupes):.2f} GB)")
    for f in keep:
        print("  keep", f.name)
    if not a.delete:
        print("Dry run: nothing deleted. Add --delete to remove the duplicates.")
        return
    for f in dupes:
        f.unlink()
    if prev is not None:  # so the logger compares against the new-style hash
        (a.static_dir / "latest.sha256").write_text(prev)
    print(f"Deleted {len(dupes)} duplicates.")


if __name__ == "__main__":
    main()
