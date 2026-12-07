# NYC Subway Arrival Forecasting

Can a model predict NYC subway train times more accurately than the MTA's own real-time
predictions (the ones behind station countdown clocks and transit apps)? This project logs every
MTA subway real-time feed around the clock, reconstructs what each train actually did, and trains a
LightGBM model that corrects the MTA's predictions.

**Result so far:** on three held-out days the model never saw (Dec 4–6, 2026), it cut the average
prediction error from **85.6 s to 68.8 s, a 20% reduction** versus the MTA's predictions and 17%
versus a fixed-offset baseline, with the largest gains during service disruptions.

## Results

Frozen model ([`results/frozen/`](results/frozen/)) trained on Nov 26 – Dec 2, early-stopped on
Dec 3, then scored on later days without any changes. Error is the mean absolute difference between
predicted and observed departure time, for predictions up to 30 minutes ahead on the
1/2/3/4/5/6/7 lines.

| Test day | MTA prediction | MTA + fixed offset | **Model** | Improvement vs MTA |
|---|---|---|---|---|
| Fri Dec 4 | 73.5 s | 72.7 s | **61.9 s** | 16% |
| Sat Dec 5 | 96.3 s | 91.5 s | **74.7 s** | 22% |
| Sun Dec 6 | 97.4 s | 93.4 s | **76.0 s** | 22% |
| **All (2.36M predictions)** | **85.6 s** | **82.9 s** | **68.8 s** | **20%** |

95% confidence interval for the overall improvement: 16.3–17.3 s (bootstrap over trips; it does not
capture day-to-day variation, which is why results are reported per day).

![Prediction error by horizon](results/figures/error_by_horizon.png)

**Where the model helps most, and where it still loses**

- **Disruptions.** When a line's recent MTA predictions have been more than 2 minutes off (known at
  prediction time), the improvement grows to **26%** (161 s → 120 s), versus 18% in normal conditions.
- **Close to arrival.** 27% better 0–5 minutes out; 18–19% better 10–30 minutes out.
- **Rider-level.** The model is closer than the MTA on **65%** of individual predictions. Predictions
  off by more than 2 minutes drop from 22.4% to 16.5%; by more than 5 minutes, from 4.6% to 3.1%.
- **By line.** Largest gain on the 7 (37%); smallest on the 4 (10%).
- **Where it loses.** The MTA is still closer on 35% of individual predictions, and predictions
  20–30 minutes ahead remain about 89 s off on average. The 4 line is the clearest place to improve.

Full breakdown by day, horizon, time of day, line, direction and disruption level:
[`results/v0_evaluation_departure.md`](results/v0_evaluation_departure.md).

## Findings beyond the score

1. **The MTA's predicted times correspond to departure, not arrival.** Matching predictions against
   train-position reports shows trains actually stop at the platform about 50 seconds before the
   predicted time (median dwell 52 s), and the MTA's predictions are centered on the moment the train
   leaves. The main comparison therefore uses departure. Measured against arrival, the model's error
   is 70.5 s versus 92.8 s for the MTA and 87.0 s for the MTA plus a fixed offset (19% better than the
   fixed offset).
2. **The MTA's errors are systematic, not random.** A model given only information available at
   prediction time (where the train is, how stale its position report is, the station, the time of
   day, and how wrong recent predictions on the same line were) recovers about a fifth of the error.
3. **No single input carries the model.** Retraining without the station removes 4.5 s of the gain;
   without train-position inputs, 5.2 s; without recent-error inputs, 1.3 s. Gain-based "feature
   importance" ranked the station at 58%, which overstates its unique contribution, a reminder to
   check importance with ablations.
4. **The MTA's two feed versions disagree.** The newer v2 feed predicts later than v1 close to
   arrival on every line (by 2–40 s on average), most strongly on the
   1–7 lines (only 5% of predictions identical within 2 minutes of arrival). See [`logger/compare_v1_v2.py`](logger/compare_v1_v2.py).

## Method

1. **Data collection.** A logger on a cloud server downloads all 17 MTA subway feeds (8 line groups ×
   v1 and v2, plus service alerts) every 30 seconds, 24/7, since Nov 26, 2026. About 4 GB of raw
   snapshots per day are compressed 60–80× and checked by automated integrity audits
   ([`logger/`](logger/)).
2. **Ground truth.** For every train and stop, *arrival* is the first train-position report saying the
   train is stopped there; *departure* is the time the v2 feed keeps for a stop once the train has
   passed it. Frozen or stale feed snapshots are detected and skipped
   ([`ingest/parse_snapshots.py`](ingest/parse_snapshots.py)).
3. **Dataset.** Each MTA prediction (sampled every 2 minutes, up to 30 minutes ahead) is joined to the
   train's observed arrival and departure: about 11.5 million examples over 11 days
   ([`ingest/build_dataset.py`](ingest/build_dataset.py)).
4. **Model.** LightGBM learns a correction to the MTA's prediction from features known at prediction
   time only. The split is by date (train → validation → later test days), so test days are entirely
   in the future relative to training ([`models/train_v0.py`](models/train_v0.py)).
5. **Baselines.** The raw MTA prediction, and the MTA prediction plus a fixed correction per
   horizon learned from the training days.

## Limitations

- Three test days so far (more are added as data comes in); the training week includes Thanksgiving.
- Only the 1/2/3/4/5/6/7 lines so far, though the logger records every line.
- Departure times come from the MTA's own feed; the arrival-based comparison, which uses independent
  train-position reports, confirms the gain.
- Files are split at midnight UTC, so a "day" ends at 7 PM New York time.

## Next steps

- Keep scoring the frozen model on new days; train an improved v1 on more weeks and freeze it before
  testing.
- Calibrated prediction ranges ("arrives in 3–5 min, 80% confident") instead of single numbers.
- A transfer advisor: when is switching between local and express trains (e.g. at 96 St) worth it,
  for a given destination, evaluated by replaying historical trips.

## Reproduce

```bash
pip install -r requirements.txt     # macOS also needs: brew install libomp
cp config.sh.example config.sh      # set your server, if you run the logger
./fetch_data.sh                     # copy finished days from the logging server
./run_v0.sh                         # parse -> dataset -> train + evaluate
python3 models/evaluate_v0.py --data data/ds_v2_1234567.parquet \
    --model results/frozen/v0_departure_model.txt
python3 analysis/plot_results.py results/frozen/v0_departure_test_mae.csv
```

Server setup for the logger: [`logger/SETUP.md`](logger/SETUP.md).

## Repository layout

```
logger/     24/7 feed logger, nightly compression, health checks, storage audit, v1/v2 comparison
ingest/     raw snapshots -> parquet tables -> modeling dataset
models/     training (train_v0.py) and detailed evaluation (evaluate_v0.py)
analysis/   figures
results/    frozen model, result tables, figures
```

## Data

Uses MTA real-time subway data under the MTA's data feed terms. The MTA does not guarantee the
accuracy, completeness or timeliness of its data. Raw data is not stored in this repository.
