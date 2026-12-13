#!/usr/bin/env bash
# Copy packed (finished) days from the server into ./data/ on this Mac.
# Only new files are transferred, so rerun it any time to pick up new days.
# Usage:  ./fetch_data.sh                          (1-7 lines, v2 and v1)
#         ./fetch_data.sh v2/ace v1/ace            (any feeds you name)
#         ./fetch_data.sh --all                    (everything finished: every line group,
#                                                   v1 + v2, service alerts, static GTFS and
#                                                   the per-poll status logs, live-test predictions;
#                                                   a full local backup)
set -euo pipefail
# Server address lives in config.sh, which git ignores. To set it up:
#   cp config.sh.example config.sh   and put your server's user@address in it.
CONFIG="$(cd "$(dirname "$0")" && pwd)/config.sh"
[ -f "$CONFIG" ] || { echo "Missing config.sh: copy config.sh.example to config.sh and set SERVER"; exit 1; }
source "$CONFIG"
cd "$(dirname "$0")"

if [ "${1:-}" = "--all" ]; then
  # Only packed days (.tar.xz) are copied, never the half-written current day.
  mkdir -p data
  rsync -av --prune-empty-dirs \
    --include='*/' --include='raw/**.tar.xz' --include='static/**' --include='status/**' --include='live/**' \
    --exclude='*' "$SERVER:/srv/subway-data/" data/
  echo; du -sh data/raw data/static data/status data/live 2>/dev/null
  exit 0
fi

FEEDS=("$@"); [ ${#FEEDS[@]} -eq 0 ] && FEEDS=(v2/1234567 v1/1234567)

for f in "${FEEDS[@]}"; do
  mkdir -p "data/raw/$f"
  echo "== $f"
  rsync -av --include='*.tar.xz' --exclude='*' "$SERVER:/srv/subway-data/raw/$f/" "data/raw/$f/"
done
echo; du -sh data/raw
