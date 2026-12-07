#!/usr/bin/env bash
# Health check of the server and data, run from your Mac.
# Usage:  ./check.sh            quick check (a few seconds)
#         ./check.sh --audit    also verify every stored archive (several minutes)
set -euo pipefail
# Server address lives in config.sh, which git ignores. To set it up:
#   cp config.sh.example config.sh   and put your server's user@address in it.
CONFIG="$(cd "$(dirname "$0")" && pwd)/config.sh"
[ -f "$CONFIG" ] || { echo "Missing config.sh: copy config.sh.example to config.sh and set SERVER"; exit 1; }
source "$CONFIG"
D=/srv/subway-data
L=/opt/subway-logger

ssh "$SERVER" "
echo '== service'; systemctl is-active subway-logger; systemctl show subway-logger -p ActiveEnterTimestamp -p NRestarts
echo; echo '== yesterday (full day)'; python3 $L/healthcheck.py --data-dir $D | tail -22
echo; echo '== today so far'; python3 $L/healthcheck.py --data-dir $D --date today | tail -2
echo; echo '== freshness'; date -u +'now: %H:%M:%S UTC'
python3 $L/verify_feed.py --data-dir $D --version v2 --feed 1234567 | grep 'feed timestamp'
python3 $L/verify_feed.py --data-dir $D --version v1 --feed 1234567 | grep 'feed timestamp'
echo; echo '== warnings in last 24h'; sudo journalctl -u subway-logger --since '24 hours ago' | grep -c WARNING || true
echo; echo '== packing + disk'; tail -3 $D/pack.log; df -h / | tail -1
"

if [ "${1:-}" = "--audit" ]; then
  echo; echo "== full storage audit (several minutes)"
  ssh "$SERVER" "nice -n 19 python3 $L/audit_storage.py --data-dir $D"
fi
