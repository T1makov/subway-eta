# Model v0 evaluation, target = arrival
Train: through 2026-12-02 (7,770,924 rows). Early stopping on 2026-12-03. Test: 2026-12-04, 2026-12-05, 2026-12-06 (2,450,722 rows, never seen in training). MAE in seconds; lower is better.
Model: frozen file `v0_arrival_model.txt` (1995 trees), trained once on the training days and not changed since.

## Per test day
| day | n | MTA | MTA+fixed | model | improvement vs MTA |
|---|---|---|---|---|---|
| 2026-12-04 | 1,174,289 | 87.4 | 76.0 | 61.0 | 30% |
| 2026-12-05 | 760,332 | 95.9 | 96.1 | 69.7 | 27% |
| 2026-12-06 | 516,101 | 100.6 | 98.7 | 73.6 | 27% |
| all test days | 2,450,722 | 92.8 | 87.1 | 66.3 | 28% |

## Coverage by prediction date (New York local time)
- 2026-12-04: 00:00:00–23:58:00; 24 distinct hours with scored forecasts.
- 2026-12-05: 00:00:00–23:58:00; 24 distinct hours with scored forecasts.
- 2026-12-06: 00:00:00–18:58:00; 19 distinct hours with scored forecasts.

## By prediction horizon (minutes ahead)
| horizon | n | MTA | MTA+fixed | model | improvement vs MTA |
|---|---|---|---|---|---|
| 0-2 | 108,853 | 61.0 | 34.6 | 21.0 | 66% |
| 2-5 | 250,493 | 59.2 | 43.4 | 28.1 | 53% |
| 5-10 | 423,470 | 73.3 | 64.5 | 47.1 | 36% |
| 10-20 | 839,333 | 95.9 | 92.4 | 71.2 | 26% |
| 20-30 | 828,431 | 113.9 | 113.2 | 88.7 | 22% |

## By time of day (New York)
| time of day | n | MTA | MTA+fixed | model | improvement vs MTA |
|---|---|---|---|---|---|
| night 0-6 | 348,746 | 108.2 | 107.7 | 82.7 | 24% |
| AM peak 6-10 | 516,279 | 87.2 | 76.2 | 58.1 | 33% |
| midday 10-16 | 758,566 | 94.6 | 89.2 | 67.7 | 28% |
| PM peak 16-20 | 524,746 | 87.4 | 80.2 | 61.2 | 30% |
| evening 20-24 | 302,385 | 89.5 | 88.3 | 66.9 | 25% |

## By route
| route | n | MTA | MTA+fixed | model | improvement vs MTA |
|---|---|---|---|---|---|
| 1 | 505,629 | 82.4 | 77.2 | 61.1 | 26% |
| 2 | 468,540 | 95.0 | 88.4 | 68.5 | 28% |
| 3 | 175,230 | 92.9 | 90.3 | 71.5 | 23% |
| 4 | 254,422 | 124.5 | 114.8 | 96.7 | 22% |
| 5 | 171,594 | 104.7 | 97.2 | 76.0 | 27% |
| 6 | 429,905 | 84.9 | 81.4 | 63.3 | 25% |
| 6X | 43,820 | 70.6 | 59.7 | 51.7 | 27% |
| 7 | 353,787 | 86.8 | 84.0 | 52.0 | 40% |
| 7X | 22,116 | 89.2 | 69.0 | 48.7 | 45% |
| GS | 25,679 | 117.0 | 90.0 | 16.8 | 86% |

## By direction
| direction | n | MTA | MTA+fixed | model | improvement vs MTA |
|---|---|---|---|---|---|
| 0 (northbound) | 1,177,061 | 91.5 | 83.7 | 64.2 | 30% |
| 1 (southbound) | 1,273,661 | 94.0 | 90.1 | 68.3 | 27% |

## By recent forecast bias
Condition = magnitude of recent MTA forecast bias on this route/direction before the prediction (known at prediction time).
| condition | n | MTA | MTA+fixed | model | improvement vs MTA |
|---|---|---|---|---|---|
| normal (< 1 min) | 1,996,794 | 89.3 | 85.5 | 65.5 | 27% |
| elevated (1-2 min) | 417,120 | 104.3 | 89.2 | 67.8 | 35% |
| high recent bias (> 2 min) | 35,509 | 152.4 | 151.1 | 98.1 | 36% |
| no recent info | 1,299 | 119.8 | 100.7 | 82.3 | 31% |

## When the MTA was badly wrong (after the fact)
| MTA outcome | n | MTA | MTA+fixed | model | improvement vs MTA |
|---|---|---|---|---|---|
| MTA off by <= 3 min | 2,155,941 | 62.9 | 55.9 | 45.1 | 28% |
| MTA off by > 3 min | 294,781 | 311.7 | 315.0 | 222.0 | 29% |

## Rider-level measures
- Model closer than the MTA on **67%** of individual predictions; MTA closer on 33%; tied on 0%.
- Off by more than 2 minutes: MTA **22.7%**, model **15.7%**.
- Off by more than 5 minutes: MTA 4.56%, model 3.05%.
- Median error: MTA 64 s, model 35 s.
- Overall improvement over MTA: 26.4 s MAE (95% CI 26.0 to 27.0, resampling trips; does not capture day-to-day variation).
