# Model v0 evaluation, target = departure
Train: through 2026-12-02 (7,502,570 rows). Early stopping on 2026-12-03. Test: 2026-12-04, 2026-12-05, 2026-12-06 (2,360,310 rows, never seen in training). MAE in seconds; lower is better.
Model: frozen file `v0_departure_model.txt` (1919 trees), trained once on the training days and not changed since.

## Per test day
| day | n | MTA | MTA+fixed | model | improvement vs MTA |
|---|---|---|---|---|---|
| 2026-12-04 | 1,131,020 | 73.5 | 72.7 | 60.8 | 17% |
| 2026-12-05 | 733,266 | 96.3 | 91.5 | 70.5 | 27% |
| 2026-12-06 | 496,024 | 97.5 | 93.5 | 73.0 | 25% |
| all test days | 2,360,310 | 85.6 | 82.9 | 66.4 | 22% |

## Coverage by prediction date (New York local time)
- 2026-12-04: 00:00:00–23:58:00; 24 distinct hours with scored forecasts.
- 2026-12-05: 00:00:00–23:58:00; 24 distinct hours with scored forecasts.
- 2026-12-06: 00:00:00–18:58:00; 19 distinct hours with scored forecasts.

## By prediction horizon (minutes ahead)
| horizon | n | MTA | MTA+fixed | model | improvement vs MTA |
|---|---|---|---|---|---|
| 0-2 | 103,876 | 40.1 | 40.3 | 27.6 | 31% |
| 2-5 | 241,306 | 47.5 | 46.6 | 33.0 | 31% |
| 5-10 | 408,180 | 65.4 | 64.0 | 49.5 | 24% |
| 10-20 | 807,804 | 89.3 | 86.5 | 70.3 | 21% |
| 20-30 | 799,044 | 109.6 | 105.3 | 86.1 | 21% |

## By time of day (New York)
| time of day | n | MTA | MTA+fixed | model | improvement vs MTA |
|---|---|---|---|---|---|
| night 0-6 | 336,231 | 109.1 | 105.0 | 83.1 | 24% |
| AM peak 6-10 | 498,333 | 72.3 | 71.5 | 57.4 | 21% |
| midday 10-16 | 730,852 | 87.9 | 84.9 | 67.9 | 23% |
| PM peak 16-20 | 504,532 | 78.1 | 75.7 | 61.6 | 21% |
| evening 20-24 | 290,362 | 88.7 | 84.1 | 66.8 | 25% |

## By route
| route | n | MTA | MTA+fixed | model | improvement vs MTA |
|---|---|---|---|---|---|
| 1 | 491,624 | 74.1 | 71.1 | 60.2 | 19% |
| 2 | 458,706 | 89.2 | 86.7 | 68.9 | 23% |
| 3 | 170,017 | 88.4 | 84.6 | 68.7 | 22% |
| 4 | 246,274 | 109.5 | 108.6 | 96.6 | 12% |
| 5 | 163,095 | 95.9 | 94.8 | 77.3 | 19% |
| 6 | 416,968 | 80.9 | 77.4 | 63.2 | 22% |
| 6X | 42,291 | 59.2 | 57.0 | 51.4 | 13% |
| 7 | 336,395 | 87.4 | 83.6 | 52.5 | 40% |
| 7X | 20,780 | 61.7 | 64.4 | 49.7 | 20% |
| GS | 14,160 | 13.6 | 13.2 | 11.1 | 19% |

## By direction
| direction | n | MTA | MTA+fixed | model | improvement vs MTA |
|---|---|---|---|---|---|
| 0 (northbound) | 1,126,380 | 80.6 | 78.2 | 63.6 | 21% |
| 1 (southbound) | 1,233,930 | 90.2 | 87.1 | 68.9 | 24% |

## By recent forecast bias
Condition = magnitude of recent MTA forecast bias on this route/direction before the prediction (known at prediction time).
| condition | n | MTA | MTA+fixed | model | improvement vs MTA |
|---|---|---|---|---|---|
| normal (< 1 min) | 1,954,679 | 77.3 | 75.2 | 61.5 | 20% |
| elevated (1-2 min) | 325,652 | 116.8 | 111.2 | 84.6 | 28% |
| no recent info | 1,784 | 65.5 | 68.5 | 60.3 | 8% |
| high recent bias (> 2 min) | 78,195 | 162.8 | 156.5 | 112.9 | 31% |

## When the MTA was badly wrong (after the fact)
| MTA outcome | n | MTA | MTA+fixed | model | improvement vs MTA |
|---|---|---|---|---|---|
| MTA off by <= 3 min | 2,063,383 | 53.9 | 52.4 | 43.2 | 20% |
| MTA off by > 3 min | 296,927 | 305.8 | 295.0 | 227.4 | 26% |

## Rider-level measures
- Model closer than the MTA on **65%** of individual predictions; MTA closer on 35%; tied on 0%.
- Off by more than 2 minutes: MTA **22.4%**, model **15.7%**.
- Off by more than 5 minutes: MTA 4.61%, model 2.90%.
- Median error: MTA 50 s, model 36 s.
- Overall improvement over MTA: 19.2 s MAE (95% CI 18.7 to 19.8, resampling trips; does not capture day-to-day variation).
