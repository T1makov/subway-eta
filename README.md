# NYC Subway Arrival Forecasting

Can train-position updates make the MTA's subway forecasts more accurate? This project records the MTA's real-time feeds, reconstructs station stops, and uses LightGBM to correct the published forecasts.

## Results at a glance

On **2.36 million offline forecasts** from the NYC subway's 1–7 line group, LightGBM reduced departure prediction mean absolute error from **85.6 s to 66.4 s**: **22% lower** than the raw MTA forecast and **20% lower** than a horizon-specific offset. Departure is estimated from a later MTA feed update, not measured independently.

| Evaluation date (New York) | Forecasts | Raw MTA | MTA + offset | LightGBM |
|---|---:|---:|---:|---:|
| 12-04 | 1,131,020 | 73.5 s | 72.7 s | **60.8 s** |
| 12-05 | 733,266 | 96.3 s | 91.5 s | **70.5 s** |
| 12-06 | 496,024 | 97.5 s | 93.5 s | **73.0 s** |
| **Overall** | **2,360,310** | **85.6 s** | **82.9 s** | **66.4 s** |

![Departure error by forecast horizon](results/benchmark/departure_by_horizon.svg)

The largest gains came under five minutes out (31% vs. raw MTA). At 20–30 minutes out, the model still missed by 86 s on average.

A separate LightGBM model, scored against the first vehicle report that a train had stopped, reduced **arrival** MAE from **92.8 s to 66.3 s** (28% lower) across 2.45 million forecasts. It beat the 87.1 s offset baseline by 24%. [Arrival breakdown](results/benchmark/arrival.md) · [CSV](results/benchmark/arrival_by_horizon.csv).

See the [departure breakdown](results/benchmark/departure.md) for route, horizon, and time-of-day results. Dec 4 and 5 cover 24 local hours; Dec 6 ends at 6:58 p.m. Dec 4 had already been inspected during development. The revised pipeline waits until past stop estimates appear in a snapshot before using them as predictors. The [original offline results](results/frozen/) are unchanged.

## How it works

1. **Collect:** Poll 16 GTFS-Realtime train feeds every 30 seconds and the service-alert feed every five minutes. Archive the snapshots and check for stale or missing updates.
2. **Match:** Join forecasts to later station-stop observations in DuckDB. A vehicle's first stopped report is the arrival proxy. The departure proxy is the timestamp retained by the MTA trip-update feed after the stop, not an independently measured departure.
3. **Predict:** Learn a correction to the MTA forecast using horizon, station, train position and recent errors that had already appeared in the feed. Compare it with the raw forecast and the training-only median correction per horizon.

Training ended Dec 2 and early stopping used Dec 3. Dec 4–6 are three out-of-training evaluation dates, not three untouched full days. Dec 4 was inspected during development. Archives are packed by UTC date; performance is grouped by New York date. The revised report prints the scored hours for each date. Results cover matched forecasts with a horizon up to 30 minutes; unmatched records and label errors above 15 minutes are excluded. A follow-up should also report errors without that cutoff.

## Run it

Use Python 3.10+. On macOS, LightGBM may also need `brew install libomp`.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python analysis/synthetic_demo.py
```

The demo creates small fake GTFS feeds and runs parsing, the DuckDB join, training, and evaluation. It needs no server or private data. Its scores are **not** evidence of MTA performance.

For the real benchmark, put the date-packed archives under `data/raw/v2/1234567/`, then run:

```bash
./run_v0.sh
python models/evaluate_v0.py --data data/ds_v2_1234567.parquet \
  --model results/asof/v0_departure_model.txt --out results/asof
```

The revised run writes to `results/asof/` without overwriting the original results. Raw archives are not checked in. For collecting your own data, see the [logger setup guide](logger/SETUP.md).
