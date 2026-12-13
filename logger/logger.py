#!/usr/bin/env python3
"""
NYC subway GTFS-realtime logger.

Every 30 seconds, downloads every MTA subway feed (v2 and v1), plus the
subway service-alerts feed, and saves each raw response gzipped to disk.
Once an hour it also downloads the "supplemented" static schedule and
keeps a copy whenever it changes.

Only uses the Python standard library (Python 3.10+).

Layout (all dates and times are UTC, so daylight-saving changes never
create duplicate or missing file names):

    DATA_DIR/
      raw/<version>/<feed>/<YYYY-MM-DD>/<HHMMSS>.pb.gz   one file per snapshot
      static/gtfs_supplemented_<YYYY-MM-DDTHHMMSSZ>.zip  only when changed
      status/<YYYY-MM-DD>.csv                            one row per download attempt

Run:  python3 logger.py --data-dir /srv/subway-data
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import logging
import os
import signal
import threading
import time
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

BASE = "https://api-endpoint.mta.info/Dataservice/mtagtfsfeeds/"

# Line-group feeds. The same names exist under nyct-v2%2F (new) and nyct%2F (old).
LINE_GROUPS = {
    "1234567": "gtfs",
    "ace": "gtfs-ace",
    "bdfm": "gtfs-bdfm",
    "g": "gtfs-g",
    "jz": "gtfs-jz",
    "l": "gtfs-l",
    "nqrw": "gtfs-nqrw",
    "si": "gtfs-si",
}

FEEDS: dict[tuple[str, str], str] = {}
for _name, _path in LINE_GROUPS.items():
    FEEDS[("v2", _name)] = f"{BASE}nyct-v2%2F{_path}"
    FEEDS[("v1", _name)] = f"{BASE}nyct%2F{_path}"
# Subway service alerts (GTFS-realtime Alerts).
FEEDS[("alerts", "subway")] = f"{BASE}camsys%2Fsubway-alerts"

STATIC_URL = "https://rrgtfsfeeds.s3.amazonaws.com/gtfs_supplemented.zip"

POLL_SECONDS = 30
# Some feeds change slowly and are large; poll them less often.
# Must be a multiple of POLL_SECONDS. Feeds not listed use POLL_SECONDS.
FEED_POLL_SECONDS = {("alerts", "subway"): 300}
STATIC_EVERY_SECONDS = 3600
TIMEOUT_SECONDS = 10
RETRY_DELAY_SECONDS = 2
USER_AGENT = "subway-eta-research-logger/1.0"

STATUS_FIELDS = ["poll_utc", "version", "feed", "http_status", "bytes",
                 "latency_ms", "attempts", "error"]

log = logging.getLogger("logger")
stop_event = threading.Event()
status_lock = threading.Lock()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def fetch(url: str) -> tuple[int, bytes]:
    """Download a URL and return (HTTP status, body)."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, b""


def atomic_write(path: Path, data: bytes) -> None:
    """Write to a temp file then rename, so a crash never leaves a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def write_status(data_dir: Path, rows: list[dict]) -> None:
    """Append one row per download attempt to today's status CSV."""
    if not rows:
        return
    day = rows[0]["poll_utc"][:10]
    path = data_dir / "status" / f"{day}.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    with status_lock:
        new_file = not path.exists()
        with open(path, "a", newline="") as f:
            w = csv.DictWriter(f, fieldnames=STATUS_FIELDS)
            if new_file:
                w.writeheader()
            w.writerows(rows)


# ---------------------------------------------------------------------------
# Realtime feeds
# ---------------------------------------------------------------------------

def poll_one(data_dir: Path, poll_time: datetime, version: str, feed: str, url: str) -> dict:
    row = {"poll_utc": poll_time.strftime("%Y-%m-%dT%H:%M:%SZ"), "version": version,
           "feed": feed, "http_status": "", "bytes": 0, "latency_ms": "",
           "attempts": 0, "error": ""}
    start = time.monotonic()
    for attempt in (1, 2):  # one quick retry
        row["attempts"] = attempt
        try:
            status, body = fetch(url)
            row["http_status"] = status
            if status == 200 and body:
                out = (data_dir / "raw" / version / feed / poll_time.strftime("%Y-%m-%d")
                       / f"{poll_time.strftime('%H%M%S')}.pb.gz")
                atomic_write(out, gzip.compress(body, compresslevel=6))
                row["bytes"] = len(body)
                row["error"] = ""
                break
            row["error"] = f"http {status}" if status != 200 else "empty body"
        except Exception as e:  # network errors, timeouts, disk errors
            row["error"] = f"{type(e).__name__}: {e}"[:200]
        if attempt == 1 and not stop_event.is_set():
            time.sleep(RETRY_DELAY_SECONDS)
    row["latency_ms"] = int((time.monotonic() - start) * 1000)
    return row


def poll_all(data_dir: Path, pool: ThreadPoolExecutor) -> None:
    poll_time = utc_now().replace(microsecond=0)
    epoch = int(poll_time.timestamp())
    due = {key: url for key, url in FEEDS.items()
           # Round to the poll grid so a poll that fires a second late still counts.
           if (round(epoch / POLL_SECONDS) * POLL_SECONDS) % FEED_POLL_SECONDS.get(key, POLL_SECONDS) == 0}
    futures = [pool.submit(poll_one, data_dir, poll_time, v, f, url)
               for (v, f), url in due.items()]
    rows = [fut.result() for fut in futures]
    write_status(data_dir, rows)
    failed = [f"{r['version']}/{r['feed']}" for r in rows if r["error"]]
    if failed:
        log.warning("poll %s: %d/%d failed: %s", rows[0]["poll_utc"],
                    len(failed), len(rows), ", ".join(failed))


# ---------------------------------------------------------------------------
# Static schedule
# ---------------------------------------------------------------------------

def schedule_digest(body: bytes) -> str:
    """Hash of the files inside the schedule zip, not of the zip itself.

    The MTA rebuilds gtfs_supplemented.zip every hour with fresh file timestamps,
    so the zip's bytes change even when the schedule inside is identical. Hashing
    the bytes saved a ~20 MB copy every hour (~0.5 GB a day).
    """
    try:
        h = hashlib.sha256()
        with zipfile.ZipFile(io.BytesIO(body)) as z:
            for name in sorted(z.namelist()):
                h.update(name.encode() + b"\0")
                with z.open(name) as f:  # streamed: stop_times.txt is ~140 MB unzipped
                    for chunk in iter(lambda: f.read(1 << 20), b""):
                        h.update(chunk)
                h.update(b"\0")
        return h.hexdigest()
    except zipfile.BadZipFile:
        return hashlib.sha256(body).hexdigest()


def fetch_static(data_dir: Path) -> None:
    """Download the supplemented schedule; keep a copy only if its contents changed."""
    static_dir = data_dir / "static"
    static_dir.mkdir(parents=True, exist_ok=True)
    marker = static_dir / "latest.sha256"
    try:
        status, body = fetch(STATIC_URL)
        if status != 200 or not body:
            log.warning("static schedule download failed: http %s", status)
            return
        digest = schedule_digest(body)
        if marker.exists() and marker.read_text().strip() == digest:
            return  # unchanged
        stamp = utc_now().strftime("%Y-%m-%dT%H%M%SZ")
        atomic_write(static_dir / f"gtfs_supplemented_{stamp}.zip", body)
        atomic_write(marker, digest.encode())
        log.info("saved new static schedule %s (%d KB)", stamp, len(body) // 1024)
    except Exception as e:
        log.warning("static schedule error: %s: %s", type(e).__name__, e)


def static_loop(data_dir: Path) -> None:
    while not stop_event.is_set():
        fetch_static(data_dir)
        stop_event.wait(STATIC_EVERY_SECONDS)


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-dir", default="./data", type=Path)
    parser.add_argument("--once", action="store_true",
                        help="poll every feed once and exit (for testing)")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    data_dir: Path = args.data_dir.resolve()
    data_dir.mkdir(parents=True, exist_ok=True)

    def handle_stop(signum, frame):
        log.info("received signal %s, stopping after current poll", signum)
        stop_event.set()

    signal.signal(signal.SIGTERM, handle_stop)
    signal.signal(signal.SIGINT, handle_stop)

    with ThreadPoolExecutor(max_workers=len(FEEDS)) as pool:
        if args.once:
            poll_all(data_dir, pool)
            fetch_static(data_dir)
            log.info("single poll done; data in %s", data_dir)
            return

        log.info("logging %d feeds every %ds into %s", len(FEEDS), POLL_SECONDS, data_dir)
        threading.Thread(target=static_loop, args=(data_dir,), daemon=True).start()

        while not stop_event.is_set():
            # Sleep until the next :00 or :30 boundary so polls line up across days.
            now = time.time()
            stop_event.wait(POLL_SECONDS - (now % POLL_SECONDS))
            if stop_event.is_set():
                break
            try:
                poll_all(data_dir, pool)
            except Exception:
                log.exception("unexpected error in poll; continuing")

    log.info("stopped")


if __name__ == "__main__":
    main()
