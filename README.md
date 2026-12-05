# subway-eta

Should you transfer between local and express trains on the NYC subway? This project
predicts arrival-time distributions from the MTA's real-time feeds and uses them to
pick the best plan for a trip (stay on the local, switch to the express, switch back),
evaluated by replaying historical trips.

## Status

- [x] `logger/` — 24/7 collector for all MTA subway GTFS-realtime feeds (v1 + v2) and alerts. See `logger/SETUP.md`.
- [x] `ingest/` — raw snapshots → parquet (`parse_snapshots.py`), joined with observed arrivals (`build_dataset.py`)
- [x] Actual arrival = first train-position report STOPPED_AT the stop; departure = time v2 keeps for a passed stop
- [ ] `analysis/` — MTA prediction accuracy audit
- [x] `models/train_v0.py` — LightGBM correction of MTA predictions, held-out-day evaluation (`./run_v0.sh`)
- [ ] Calibrated prediction intervals
- [ ] `advisor/` — transfer advisor and historical replay

## Data

MTA real-time data, used under the MTA's data feed terms. Raw data is not stored in this repository.
