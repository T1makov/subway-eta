#!/usr/bin/env bash
# Install (or update) the live shadow test on the server, from your Mac.
# Model variants come from results/<folder>, named on the server as given below.
# Usage (in the repo):  ./live/install_live.sh
set -euo pipefail
cd "$(dirname "$0")/.."
CONFIG="$PWD/config.sh"
[ -f "$CONFIG" ] || { echo "Missing config.sh: copy config.sh.example to config.sh and set SERVER"; exit 1; }
source "$CONFIG"

# local results folder  ->  variant name on the server
VARIANTS=("results/frozen_asof:frozen_dec7" "results/latest:latest_dec12")

echo "== copying code and models"
ssh "$SERVER" 'rm -rf /tmp/subway-live && mkdir -p /tmp/subway-live/models'
scp -q live/live_predict.py live/subway-live.service models/train_v0.py models/asof.py "$SERVER":/tmp/subway-live/
for v in "${VARIANTS[@]}"; do
  src="${v%%:*}"; name="${v##*:}"
  for t in departure arrival; do [ -f "$src/v0_${t}_model.txt" ] || { echo "missing $src/v0_${t}_model.txt"; exit 1; }; done
  ssh "$SERVER" "mkdir -p /tmp/subway-live/models/$name"
  scp -q "$src"/v0_departure_model.txt "$src"/v0_arrival_model.txt "$SERVER":/tmp/subway-live/models/"$name"/
done

echo "== installing (first run also sets up a Python environment; takes a few minutes)"
ssh "$SERVER" 'set -e
  dpkg -s python3-venv >/dev/null 2>&1 || sudo apt-get install -y -qq python3-venv
  sudo mkdir -p /opt/subway-live
  if [ ! -x /opt/subway-live/venv/bin/python ]; then
    sudo python3 -m venv /opt/subway-live/venv
    sudo /opt/subway-live/venv/bin/pip install -q --upgrade pip
    sudo /opt/subway-live/venv/bin/pip install -q "lightgbm>=4.3" pandas numpy gtfs-realtime-bindings
  fi
  sudo install -m 644 /tmp/subway-live/*.py /opt/subway-live/
  sudo rm -rf /opt/subway-live/models && sudo cp -r /tmp/subway-live/models /opt/subway-live/models
  sudo chmod -R a+rX /opt/subway-live/models
  sudo install -m 644 /tmp/subway-live/subway-live.service /etc/systemd/system/subway-live.service
  sudo mkdir -p /srv/subway-data/live && sudo chown subway:subway /srv/subway-data/live
  sudo systemctl daemon-reload
  sudo systemctl enable -q subway-live
  sudo systemctl restart subway-live
  sleep 45
  systemctl is-active subway-live
  sudo journalctl -u subway-live -n 6 --no-pager -o cat
  free -m | head -2
  systemctl is-active subway-logger'
echo "== done"
