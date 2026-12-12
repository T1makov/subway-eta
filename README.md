# NYC Subway Arrival Forecasting

Can train-position updates make the MTA's subway forecasts more accurate? This project records the MTA's real-time feeds, reconstructs station stops, and uses LightGBM to correct the published forecasts.

## Results at a glance

The two models were frozen on Dec 7 and scored on the seven days after their training data ended (Dec 4–10, 2026). That covers **7.17 million departure forecasts** from the NYC subway's 1–7 line group. LightGBM reduced departure mean absolute error (MAE) from **78.8 s to 63.2 s**. That is **20% lower** than the raw MTA forecast and **14% lower** than the stronger of two baselines, a fixed correction per station and horizon. On Dec 7–10, which were never examined during development, MAE fell from **75.3 s to 61.7 s** (18% vs. MTA, 13% vs. that baseline). Departure is estimated from a later MTA feed update, not measured independently.

| Date (New York) | Forecasts | Raw MTA | MTA + horizon offset | MTA + station offset | LightGBM |
|---|---:|---:|---:|---:|---:|
| Fri 12-04 ¹ | 1,131,020 | 73.5 s | 72.7 s | 69.8 s | **60.8 s** |
| Sat 12-05 | 733,266 | 96.3 s | 91.5 s | 86.2 s | **70.5 s** |
| Sun 12-06 | 661,965 | 93.0 s | 89.0 s | 84.6 s | **69.7 s** |
| Mon 12-07 | 1,204,330 | 79.1 s | 77.9 s | 74.1 s | **65.8 s** |
| Tue 12-08 | 1,218,850 | 71.7 s | 71.3 s | 67.8 s | **58.2 s** |
| Wed 12-09 | 1,242,506 | 71.5 s | 70.8 s | 67.0 s | **57.9 s** |
| Thu 12-10 | 978,531 | 79.9 s | 78.6 s | 74.9 s | **65.8 s** |
| **Dec 7–10 (never examined)** | **4,644,217** | **75.3 s** | **74.4 s** | **70.7 s** | **61.7 s** |
| **All seven days** | **7,170,468** | **78.8 s** | **77.2 s** | **73.4 s** | **63.2 s** |

¹ Dec 4 was inspected during development.

![Departure error by forecast horizon](results/forward/departure_by_horizon.svg)

The model was lowest on every one of the seven days, in every horizon bucket, at every time of day and on every route. The largest gain came under two minutes out: 25.7 s vs. 38.1 s for the MTA, and 28% lower than the station offset. At 20–30 minutes out it still missed by 81.5 s on average. The model was closer than the MTA on 63% of individual forecasts, and the share of forecasts off by more than two minutes fell from 19.6% to 14.3%.

A separate LightGBM model, scored against the first vehicle report that a train had stopped, reduced **arrival** MAE from **90.0 s to 63.5 s** (29% lower) across 7.44 million forecasts. It beat the per-station offset (75.6 s) by 16%. On Dec 7–10 alone, arrival MAE fell from 88.9 s to 62.2 s.

Full breakdowns by day, horizon, time of day, route and service conditions: [departure](results/forward/forward_departure.md) · [arrival](results/forward/forward_arrival.md) · CSVs in [`results/forward/`](results/forward/).

### Is the gain a labeling quirk?

The MTA forecast and the model are scored against the same labels, so a label definition that favored the model would show up as a constant offset. The per-station offset baseline tests that: it learns the typical gap between the MTA forecast and the label at each station and horizon, using training days only. It closes about a third of the gap (78.8 s → 73.4 s for departure). The remaining two-thirds depend on the current state of the line, which a constant can't capture:

- **Near the stop:** the model is 28% better than the station offset at 0–2 minutes out, vs. 12% at 20–30 minutes.
- **When service is off schedule:** when forecasts for the same route and direction over the previous 15 minutes had been off by more than two minutes on average, departure MAE fell from 161.3 s (MTA) and 149.3 s (station offset) to 118.1 s.

Both labels still come from MTA systems. A fully independent check would need timings recorded on a platform.

## How it works

1. **Collect:** Poll 16 GTFS-Realtime train feeds every 30 seconds and the service-alert feed every five minutes. Archive the snapshots and check for stale or missing updates.
2. **Match:** Join forecasts to later station-stop observations in DuckDB. A vehicle's first stopped report is the arrival proxy. The departure proxy is the timestamp retained by the MTA trip-update feed after the stop, not an independently measured departure.
3. **Predict:** Learn a correction to the MTA forecast using horizon, station, train position and recent errors that had already appeared in the feed. Compare it with the raw forecast and two fixed corrections learned on training days only: the median per horizon bucket, and the median per station and horizon bucket.

## Evaluation protocol

- **Training and freezing:** Training ended Dec 2 and early stopping used Dec 3. Both models were trained once, on Dec 7, and frozen. Their SHA-256 hashes are in [`results/frozen_asof/`](results/frozen_asof/).
- **Which days were seen:** Dec 4 was inspected during development. Dec 5–6 were scored in an [earlier three-day benchmark](results/benchmark/departure.md), but nothing was changed after it. Dec 7–10 were never examined before the forward test.
- **Dec 6 coverage:** The earlier benchmark covers Dec 6 only until 6:58 p.m.; this test includes the full day. That is why the benchmark reports different Dec 6 numbers (73.0 s vs. 69.7 s here).
- **Filtering:** Archives are packed by UTC date, and results are grouped by New York date. Results cover matched forecasts with a horizon up to 30 minutes; unmatched records and label errors above 15 minutes are excluded. A follow-up should also report errors without that cutoff.
- **Earlier version:** The revised pipeline waits until past stop estimates appear in a snapshot before using them as predictors. The [original offline results](results/frozen/) predate that fix and are kept unchanged.

## Run it

Use Python 3.10+. On macOS, LightGBM may also need `brew install libomp`.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python analysis/synthetic_demo.py
```

The demo creates small fake GTFS feeds and runs parsing, the DuckDB join, training, and evaluation. It needs no server or private data. Its scores are **not** evidence of MTA performance.

For the real data, put the date-packed archives under `data/raw/v2/1234567/`. Then build the dataset and score the frozen models one day at a time:

```bash
./run_v0.sh
python models/forward_eval.py --data data/ds_v2_1234567.parquet --target departure \
  --model results/frozen_asof/v0_departure_model.txt --last-day 2026-12-10 \
  --clean-from 2026-12-07 --out results/forward
python analysis/plot_forward.py results/forward/forward_departure_by_horizon.csv \
  --title "Departure forecast error" --subtitle "Dec 4–10, 2026 forward test, 7.17M forecasts" \
  --out results/forward/departure_by_horizon.svg
```

Use `--target arrival` with `v0_arrival_model.txt` for the arrival model. `./run_v0.sh` also retrains both models into `results/asof/`; that folder is not checked in, so it never overwrites the frozen ones. Raw archives are not checked in. For collecting your own data, see the [logger setup guide](logger/SETUP.md).
