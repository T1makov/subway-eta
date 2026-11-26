#!/usr/bin/env python3
"""
Pack each finished day's snapshots into one compressed .tar.xz per feed.

The logger writes one small gzipped file per feed every 30 seconds. That
wastes space: consecutive snapshots are nearly identical, but each file is
compressed on its own. Compressing a whole day together lets xz exploit the
repetition between snapshots, which typically shrinks a day many times over.
It also avoids running a small server out of file slots (inodes).

Run nightly: for every day before today (UTC) it turns
    raw/<version>/<feed>/<YYYY-MM-DD>/*.pb.gz
into
    raw/<version>/<feed>/<YYYY-MM-DD>.tar.xz      (members: HHMMSS.pb, uncompressed protobuf)
and deletes the folder only after the archive has been written and verified.

Read snapshots back with  iter_snapshots()  below; it also reads unpacked
folders and the older .tar format (members HHMMSS.pb.gz).

Run:  python3 pack_days.py --data-dir /srv/subway-data
"""

from __future__ import annotations

import argparse
import gzip
import io
import os
import shutil
import tarfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

XZ_PRESET = 6  # good ratio at modest CPU cost; one feed-day takes seconds to a few minutes


def pack_folder(day_dir: Path) -> None:
    out = day_dir.parent / f"{day_dir.name}.tar.xz"
    tmp = out.with_name(out.name + ".tmp")
    files = sorted(p for p in day_dir.iterdir() if p.name.endswith(".pb.gz"))
    raw_bytes = 0
    with tarfile.open(tmp, "w:xz", preset=XZ_PRESET) as tar:
        for f in files:
            data = gzip.decompress(f.read_bytes())
            raw_bytes += len(data)
            info = tarfile.TarInfo(name=f.name[: -len(".gz")])  # HHMMSS.pb
            info.size = len(data)
            info.mtime = int(f.stat().st_mtime)
            tar.addfile(info, io.BytesIO(data))
    # Verify the archive is complete and readable before deleting anything.
    with tarfile.open(tmp, "r:xz") as tar:
        names = tar.getnames()
    if len(names) != len(files):
        tmp.unlink()
        raise RuntimeError(f"verification failed for {day_dir}")
    os.replace(tmp, out)
    shutil.rmtree(day_dir)
    print(f"packed {day_dir} -> {out.name}: {len(files)} snapshots, "
          f"{raw_bytes / 1e6:.0f} MB raw -> {out.stat().st_size / 1e6:.1f} MB")


def iter_snapshots(path: Path) -> Iterator[tuple[str, bytes]]:
    """Yield (HHMMSS, raw protobuf bytes) from a .tar.xz, an older .tar, or an unpacked day folder."""
    path = Path(path)
    if path.name.endswith((".tar.xz", ".tar")):
        with tarfile.open(path, "r:*") as tar:
            for m in sorted(tar.getmembers(), key=lambda m: m.name):
                data = tar.extractfile(m).read()
                if m.name.endswith(".gz"):
                    data = gzip.decompress(data)
                yield m.name.split(".")[0], data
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
