#!/usr/bin/env python3
"""
Pack each finished day's snapshots into one .tar file per feed.

The logger writes ~49,000 small files per day (17 feeds x 2,880 polls).
Left alone, that runs a small server out of file slots (inodes) within
weeks and makes backups slow. Run this nightly: for every day before today
(UTC) it turns  raw/<version>/<feed>/<YYYY-MM-DD>/*.pb.gz  into
raw/<version>/<feed>/<YYYY-MM-DD>.tar  and deletes the folder only after
the tar has been written and verified.

The files inside are already gzipped, so the tar is not compressed again.
Read them back with  iter_snapshots()  below.

Run:  python3 pack_days.py --data-dir /srv/subway-data
"""

from __future__ import annotations

import argparse
import gzip
import os
import shutil
import tarfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator


def pack_folder(day_dir: Path) -> None:
    tar_path = day_dir.with_suffix(".tar")
    tmp = tar_path.with_suffix(".tar.tmp")
    files = sorted(p for p in day_dir.iterdir() if p.name.endswith(".pb.gz"))
    with tarfile.open(tmp, "w") as tar:
        for f in files:
            tar.add(f, arcname=f.name)
    # Verify before deleting anything.
    with tarfile.open(tmp, "r") as tar:
        names = tar.getnames()
    if len(names) != len(files):
        tmp.unlink()
        raise RuntimeError(f"verification failed for {day_dir}")
    os.replace(tmp, tar_path)
    shutil.rmtree(day_dir)
    print(f"packed {day_dir} -> {tar_path.name} ({len(files)} snapshots)")


def iter_snapshots(path: Path) -> Iterator[tuple[str, bytes]]:
    """Yield (HHMMSS, raw protobuf bytes) from a packed .tar or an unpacked day folder."""
    if path.suffix == ".tar":
        with tarfile.open(path, "r") as tar:
            for m in sorted(tar.getmembers(), key=lambda m: m.name):
                yield m.name.split(".")[0], gzip.decompress(tar.extractfile(m).read())
    else:
        for f in sorted(path.glob("*.pb.gz")):
            yield f.name.split(".")[0], gzip.decompress(f.read_bytes())


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--data-dir", default="./data", type=Path)
    args = p.parse_args()

    today = datetime.now(timezone.utc).date().isoformat()
    raw = args.data_dir / "raw"
    for day_dir in sorted(raw.glob("*/*/????-??-??")):
        if day_dir.is_dir() and day_dir.name < today:
            pack_folder(day_dir)


if __name__ == "__main__":
    main()
