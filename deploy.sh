#!/usr/bin/env bash
# Push the repo to GitHub and install the logger scripts on the server.
# Restarts the logger only if logger.py itself changed.
# Usage (from your Mac, in the repo):  ./deploy.sh
set -euo pipefail
# Server address lives in config.sh, which git ignores. To set it up:
#   cp config.sh.example config.sh   and put your server's user@address in it.
CONFIG="$(cd "$(dirname "$0")" && pwd)/config.sh"
[ -f "$CONFIG" ] || { echo "Missing config.sh: copy config.sh.example to config.sh and set SERVER"; exit 1; }
source "$CONFIG"
cd "$(dirname "$0")"

echo "== pushing to GitHub"
git push

echo "== copying scripts to the server"
ssh "$SERVER" 'rm -rf /tmp/subway-deploy && mkdir -p /tmp/subway-deploy'
scp -q logger/*.py "$SERVER":/tmp/subway-deploy/

echo "== installing"
ssh "$SERVER" 'set -e
  restart=0
  cmp -s /tmp/subway-deploy/logger.py /opt/subway-logger/logger.py || restart=1
  sudo install -m 644 /tmp/subway-deploy/*.py /opt/subway-logger/
  ls /opt/subway-logger/
  if [ "$restart" = 1 ]; then
    sudo systemctl restart subway-logger && echo "logger.py changed: logger restarted"
  else
    echo "logger.py unchanged: logger left running"
  fi
  systemctl is-active subway-logger'
echo "== done"
