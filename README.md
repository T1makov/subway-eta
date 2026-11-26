# subway-eta

Should you transfer between local and express trains on the NYC subway? This project
predicts arrival-time distributions from the MTA's real-time feeds and uses them to
pick the best plan for a trip (stay on the local, switch to the express, switch back),
evaluated by replaying historical trips.

## Status

- [x] `logger/` — 24/7 collector for all MTA subway GTFS-realtime feeds (v1 + v2) and alerts. See `logger/SETUP.md`.
- [ ] `ingest/` — raw snapshots → parquet
- [ ] `labels/` — actual-arrival inference
- [ ] `analysis/` — MTA prediction accuracy audit
- [ ] `models/` — residual correction + calibrated intervals
- [ ] `advisor/` — transfer advisor and historical replay

## Data

MTA real-time data, used under the MTA's data feed terms. Raw data is not stored in this repository.
