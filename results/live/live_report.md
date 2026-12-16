# Live shadow test

Predictions written on the server in real time (4 file(s)); variants: `frozen_dec7`, `latest_dec12`. MAE in seconds.
Scored window (New York time): Sun Dec 13 00:58 to Tue Dec 15 18:14; later predictions wait for their trains to be observed.

## Departure

2,614,869 predictions from 2026-12-13 to 2026-12-15 (New York dates); 97.80% of matched predictions were on disk before the train arrived (the rest are excluded).

| date | n | MTA | frozen_dec7 | latest_dec12 |
|---|---|---|---|---|
| 2026-12-13 | 598,436 | 86.0 | 71.5 | 64.8 |
| 2026-12-14 | 1,130,359 | 73.1 | 61.7 | 60.3 |
| 2026-12-15 | 886,074 | 80.2 | 66.6 | 65.3 |
| all | 2,614,869 | 78.5 | 65.6 | 63.0 |

| horizon (min) | n | MTA | frozen_dec7 | latest_dec12 |
|---|---|---|---|---|
| 0-2 | 60,882 | 48.3 | 33.9 | 29.2 |
| 2-5 | 266,219 | 45.4 | 32.7 | 31.4 |
| 5-10 | 460,967 | 60.8 | 48.4 | 46.4 |
| 10-20 | 917,413 | 80.8 | 68.6 | 65.6 |
| 20-30 | 909,297 | 96.8 | 83.2 | 80.4 |
| all | 2,614,869 | 78.5 | 65.6 | 63.0 |

- `frozen_dec7` vs MTA: 12.8 s lower MAE (95% CI 12.3 to 13.3), 16.4% better.
- `latest_dec12` vs MTA: 15.4 s lower MAE (95% CI 14.9 to 16.0), 19.7% better.
- `frozen_dec7` minus `latest_dec12`: +2.6 s MAE (95% CI +2.4 to +2.8); lower is `latest_dec12`.

Without the 15-minute label cutoff: MTA 83.1 s, frozen_dec7 70.2 s, latest_dec12 67.4 s.

## Arrival

2,707,273 predictions from 2026-12-13 to 2026-12-15 (New York dates); 97.80% of matched predictions were on disk before the train arrived (the rest are excluded).

| date | n | MTA | frozen_dec7 | latest_dec12 |
|---|---|---|---|---|
| 2026-12-13 | 618,400 | 91.3 | 71.2 | 66.0 |
| 2026-12-14 | 1,169,168 | 86.8 | 62.0 | 61.0 |
| 2026-12-15 | 919,705 | 90.4 | 67.2 | 66.2 |
| all | 2,707,273 | 89.0 | 65.9 | 63.9 |

| horizon (min) | n | MTA | frozen_dec7 | latest_dec12 |
|---|---|---|---|---|
| 0-2 | 64,130 | 49.6 | 26.8 | 22.4 |
| 2-5 | 275,820 | 59.2 | 27.3 | 26.6 |
| 5-10 | 476,589 | 72.5 | 45.7 | 44.3 |
| 10-20 | 949,846 | 91.8 | 69.6 | 67.3 |
| 20-30 | 940,780 | 106.1 | 86.3 | 84.1 |
| all | 2,707,273 | 89.0 | 65.9 | 63.9 |

- `frozen_dec7` vs MTA: 23.2 s lower MAE (95% CI 22.7 to 23.7), 26.0% better.
- `latest_dec12` vs MTA: 25.1 s lower MAE (95% CI 24.6 to 25.6), 28.2% better.
- `frozen_dec7` minus `latest_dec12`: +2.0 s MAE (95% CI +1.8 to +2.1); lower is `latest_dec12`.

Without the 15-minute label cutoff: MTA 93.4 s, frozen_dec7 70.0 s, latest_dec12 67.9 s.

