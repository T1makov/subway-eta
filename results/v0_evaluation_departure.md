# Model v0 evaluation, target = departure
Train: through 2026-12-02 (7,503,352 rows). Early stopping on 2026-12-03. Test: 2026-12-04, 2026-12-05 (1,690,364 rows, never seen in training). MAE in seconds; lower is better.
Model: 465 trees.

## Per test day
| day | n | MTA | MTA+fixed | model | improvement vs MTA |
|---|---|---|---|---|---|
| 2026-12-04 | 1,130,970 | 73.5 | 72.7 | 62.1 | 16% |
| 2026-12-05 | 559,394 | 95.6 | 91.2 | 74.2 | 22% |

## By prediction horizon (minutes ahead)
| horizon | n | MTA | MTA+fixed | model | improvement vs MTA |
|---|---|---|---|---|---|
| 0-2 | 73,497 | 38.7 | 38.8 | 27.6 | 29% |
| 2-5 | 173,112 | 46.3 | 45.6 | 34.1 | 26% |
| 5-10 | 293,115 | 62.5 | 61.4 | 49.6 | 21% |
| 10-20 | 579,372 | 84.4 | 82.4 | 69.9 | 17% |
| 20-30 | 571,190 | 102.4 | 99.3 | 85.4 | 17% |

## By time of day (New York)
| time of day | n | MTA | MTA+fixed | model | improvement vs MTA |
|---|---|---|---|---|---|
| night 0-6 | 234,070 | 100.9 | 97.8 | 81.4 | 19% |
| AM peak 6-10 | 405,424 | 68.0 | 67.8 | 55.5 | 18% |
| midday 10-16 | 530,028 | 85.4 | 82.8 | 68.6 | 20% |
| PM peak 16-20 | 358,284 | 73.7 | 71.8 | 62.0 | 16% |
| evening 20-24 | 162,558 | 84.6 | 81.4 | 71.4 | 15% |

## By route
| route | n | MTA | MTA+fixed | model | improvement vs MTA |
|---|---|---|---|---|---|
| 1 | 343,038 | 64.8 | 62.3 | 53.8 | 17% |
| 2 | 315,343 | 85.1 | 84.0 | 72.0 | 15% |
| 3 | 107,427 | 86.6 | 84.6 | 73.0 | 16% |
| 4 | 178,445 | 96.4 | 96.2 | 88.1 | 9% |
| 5 | 136,042 | 96.3 | 95.7 | 79.9 | 17% |
| 6 | 300,313 | 78.1 | 74.7 | 63.9 | 18% |
| 6X | 42,291 | 59.2 | 57.0 | 51.0 | 14% |
| 7 | 236,311 | 86.9 | 83.6 | 57.7 | 34% |
| 7X | 20,780 | 61.7 | 64.4 | 50.7 | 18% |
| GS | 10,374 | 14.3 | 13.5 | 12.7 | 11% |

## By direction
| direction | n | MTA | MTA+fixed | model | improvement vs MTA |
|---|---|---|---|---|---|
| 0 (northbound) | 813,200 | 78.6 | 76.9 | 65.6 | 17% |
| 1 (southbound) | 877,164 | 82.9 | 80.6 | 66.6 | 20% |

## Normal vs disrupted conditions
Condition = how far off the MTA was on this line's departures in the 15 minutes before the prediction (known at prediction time).
| condition | n | MTA | MTA+fixed | model | improvement vs MTA |
|---|---|---|---|---|---|
| normal (< 1 min) | 1,455,710 | 75.3 | 73.8 | 63.0 | 16% |
| elevated (1-2 min) | 189,374 | 110.1 | 104.9 | 82.2 | 25% |
| disrupted (recent errors > 2 min) | 43,806 | 137.1 | 131.4 | 100.0 | 27% |
| no recent info | 1,474 | 69.5 | 72.1 | 62.3 | 10% |

## When the MTA was badly wrong (after the fact)
| MTA outcome | n | MTA | MTA+fixed | model | improvement vs MTA |
|---|---|---|---|---|---|
| MTA off by <= 3 min | 1,500,882 | 52.9 | 52.0 | 43.7 | 17% |
| MTA off by > 3 min | 189,482 | 301.8 | 291.4 | 244.0 | 19% |

## Rider-level measures
- Model closer than the MTA on **64%** of individual predictions; MTA closer on 36%; tied on 0%.
- Off by more than 2 minutes: MTA **20.7%**, model **15.5%**.
- Off by more than 5 minutes: MTA 3.98%, model 2.79%.
- Median error: MTA 48 s, model 36 s.
- Overall improvement over MTA: 14.7 s MAE (95% CI 14.2 to 15.2, resampling trips; does not capture day-to-day variation).

## Ablations: what each input contributes
Each variant is retrained from scratch without the listed inputs. A big increase in error means that input matters.
| variant | test MAE | vs full model |
|---|---|---|
| full model | 66.1 | +0.0 |
| without stop_id | 70.7 | +4.6 |
| without recent errors | 66.9 | +0.8 |
| without train position (stops_away, veh_age_s, veh_status) | 71.2 | +5.1 |
| MTA alone | 80.8 | +14.7 |
