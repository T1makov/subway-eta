#!/usr/bin/env bash
# Run the whole v0 pipeline on the data fetched with ./fetch_data.sh:
#   parse each new day -> build the dataset -> train + evaluate (departure and arrival).
# Training days are fixed (through Dec 2, tuned on Dec 3), so every day after Dec 3
# you fetch is new test data the model never saw.
# Usage:  ./run_v0.sh              (1-7 lines, v2)
#         ./run_v0.sh v2/ace
set -euo pipefail
shopt -s nullglob
cd "$(dirname "$0")"
FEED="${1:-v2/1234567}"; LABEL="${FEED/\//_}"

archives=(data/raw/"$FEED"/*.tar.xz)
if [ "${#archives[@]}" -eq 0 ]; then
  echo "No archives for $FEED under data/raw/. Fetch them first." >&2
  exit 1
fi
for f in "${archives[@]}"; do
  day="$(basename "$f" .tar.xz)"
  [ -f "data/parsed_asof/predictions_${LABEL}_${day}.parquet" ] && [ -f "data/parsed_asof/arrivals_${LABEL}_${day}.parquet" ] || python3 ingest/parse_snapshots.py "$f" --feed "$LABEL" --out data/parsed_asof
done
python3 ingest/build_dataset.py --feed "$LABEL" --parsed data/parsed_asof
python3 models/train_v0.py --data "data/ds_${LABEL}.parquet" --target departure --out results/asof
python3 models/train_v0.py --data "data/ds_${LABEL}.parquet" --target arrival --out results/asof
