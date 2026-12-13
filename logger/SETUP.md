# Subway logger — setup guide

Records every NYC subway GTFS-realtime feed (v2 and v1, all 8 line groups)
(every 30 seconds) plus subway service alerts (every 5 minutes), and the supplemented static
schedule whenever it changes. Raw responses are stored gzipped, by UTC date.

| File | What it does | When it runs |
|---|---|---|
| `logger.py` | Downloads 16 line feeds every 30 s, alerts every 5 min, schedule hourly (saved only when its contents change) | Always (systemd service) |
| `pack_days.py` | Packs each finished day into one compressed `.tar.xz` per feed | Nightly (cron) |
| `healthcheck.py` | Per-feed success rate, longest gap, data volume | Nightly (cron) + whenever you like |
| `verify_feed.py` | Day-one check that feeds contain what the project needs | Manually, on day 1 |
| `compare_v1_v2.py` | Compares v1 and v2 predictions made at the same moments, for one day | Manually |
| `audit_storage.py` | Decompresses every stored day, checks integrity, snapshot counts and timestamps | Manually, every week or two |
| `dedupe_static.py` | One-off cleanup: deletes hourly schedule copies saved before that fix (dry run by default) | Once |
| `subway-logger.service` | Keeps the logger running and restarts it after crashes/reboots | — |

`logger.py`, `pack_days.py` and `healthcheck.py` use only the Python standard library.
`verify_feed.py` needs `gtfs-realtime-bindings`.

---

## 1. Rent a server

Any small Linux VPS works (~$5–6/month). Pick **Ubuntu 24.04**, the smallest
plan, and **at least 40 GB of disk**. Hetzner Cloud and DigitalOcean are both fine.
Add your SSH public key when creating it (`cat ~/.ssh/id_ed25519.pub` on your
laptop; create one with `ssh-keygen -t ed25519` if you don't have one).

Then log in:

```bash
ssh root@YOUR_SERVER_IP
```

## 2. Install the logger

On the server:

```bash
apt update && apt install -y python3 python3-pip rclone
timedatectl set-timezone UTC          # cron times below assume UTC

useradd --system --create-home subway  # unprivileged user that runs the logger
mkdir -p /opt/subway-logger /srv/subway-data
chown subway:subway /srv/subway-data
```

From your laptop, copy the files up:

```bash
scp logger.py pack_days.py healthcheck.py verify_feed.py root@YOUR_SERVER_IP:/opt/subway-logger/
scp subway-logger.service root@YOUR_SERVER_IP:/etc/systemd/system/
```

## 3. Test one poll, then start it for real

```bash
sudo -u subway python3 /opt/subway-logger/logger.py --data-dir /srv/subway-data --once
ls -R /srv/subway-data | head -30
python3 /opt/subway-logger/healthcheck.py --data-dir /srv/subway-data --date today
```

All 17 feeds should show up as OK. If one fails every time (e.g. the alerts
feed), check its address on https://api.mta.info and update `FEEDS` at the
top of `logger.py`.

Then start the service:

```bash
systemctl daemon-reload
systemctl enable --now subway-logger
systemctl status subway-logger          # should say "active (running)"
journalctl -u subway-logger -f          # live log; Ctrl-C to exit
```

It now survives crashes and reboots.

## 4. Nightly packing and health report

```bash
crontab -u subway -e
```

Add:

```
15 0 * * *  python3 /opt/subway-logger/pack_days.py --data-dir /srv/subway-data >> /srv/subway-data/pack.log 2>&1
30 0 * * *  python3 /opt/subway-logger/healthcheck.py --data-dir /srv/subway-data >> /srv/subway-data/health.log 2>&1
```

Packing matters: it compresses each day as a whole (consecutive snapshots are
nearly identical, so this shrinks the data many times over) and replaces the
~45,000 small files the logger makes per day, which would otherwise
exhaust a small server's file slots within weeks.

## 5. Off-server backup (do this in week 1)

A dead server should not mean lost data. Backblaze B2 is cheap for this.
Create a B2 bucket and an application key, then:

```bash
sudo -u subway rclone config      # new remote, type "b2", name it "b2"
```

and add to the `subway` crontab:

```
0 1 * * *  rclone copy /srv/subway-data b2:YOUR-BUCKET --include "raw/**.tar.xz" --include "static/**" --include "status/**" >> /srv/subway-data/backup.log 2>&1
```

Only packed (finished) days are uploaded, never the half-finished current day.

## 6. Day-one checks

After the logger has run for an hour or so:

```bash
pip3 install --break-system-packages gtfs-realtime-bindings
python3 /opt/subway-logger/verify_feed.py --data-dir /srv/subway-data --version v2 --feed 1234567
python3 /opt/subway-logger/verify_feed.py --data-dir /srv/subway-data --version v1 --feed 1234567
du -sh /srv/subway-data                 # disk use so far
df -h /srv                              # disk left
```

What to look for:

- **Feed timestamp is recent** (under a minute old).
- **v2 shows past stops and `stop_sequence`; v1 doesn't.** This is what the
  research suggested; confirm it here.
- **Upcoming 1 trains at 116 St** (`117S` = downtown) look like the station clock.
  Stop IDs are in `stops.txt` inside the static schedule zip in `static/`.
- **Disk use:** multiply the first day's size by the number of days you plan to
  log, and make sure the disk (or the backup) can hold it.

## Every few days

```bash
tail -20 /srv/subway-data/health.log    # any feed marked LOW?
df -h /srv
```

## Reading the data later

```python
from pathlib import Path
from google.transit import gtfs_realtime_pb2
from pack_days import iter_snapshots

for hhmmss, raw in iter_snapshots(Path("raw/v2/1234567/2026-12-01.tar.xz")):
    msg = gtfs_realtime_pb2.FeedMessage()
    msg.ParseFromString(raw)
    ...
```

All file and folder names are **UTC**. Convert to New York time during analysis.
