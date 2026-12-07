# Model v0 evaluation, target = departure
Train: through 2026-12-02 (7,503,352 rows). Early stopping on 2026-12-03. Test: 2026-12-04, 2026-12-05, 2026-12-06 (2,359,483 rows, never seen in training). MAE in seconds; lower is better.
Model: frozen file `v0_departure_model.txt` (618 trees), trained once on the training days and not changed since.

## Per test day
| day | n | MTA | MTA+fixed | model | improvement vs MTA |
|---|---|---|---|---|---|
| 2026-12-04 | 1,130,970 | 73.5 | 72.7 | 61.9 | 16% |
| 2026-12-05 | 733,308 | 96.3 | 91.5 | 74.7 | 22% |
| 2026-12-06 | 495,205 | 97.4 | 93.4 | 76.0 | 22% |
| all test days | 2,359,483 | 85.6 | 82.9 | 68.8 | 20% |

## By prediction horizon (minutes ahead)
| horizon | n | MTA | MTA+fixed | model | improvement vs MTA |
|---|---|---|---|---|---|
| 0-2 | 103,837 | 40.2 | 40.3 | 29.1 | 27% |
| 2-5 | 241,217 | 47.5 | 46.6 | 34.7 | 27% |
| 5-10 | 408,042 | 65.4 | 64.0 | 51.6 | 21% |
| 10-20 | 807,521 | 89.3 | 86.5 | 72.9 | 18% |
| 20-30 | 798,766 | 109.6 | 105.3 | 89.0 | 19% |

## By time of day (New York)
| time of day | n | MTA | MTA+fixed | model | improvement vs MTA |
|---|---|---|---|---|---|
| night 0-6 | 336,587 | 108.8 | 104.8 | 85.2 | 22% |
| AM peak 6-10 | 499,799 | 72.4 | 71.5 | 58.8 | 19% |
| midday 10-16 | 731,157 | 87.9 | 85.0 | 70.2 | 20% |
| PM peak 16-20 | 503,030 | 78.1 | 75.7 | 64.3 | 18% |
| evening 20-24 | 288,910 | 88.8 | 84.2 | 71.7 | 19% |

## By route
| route | n | MTA | MTA+fixed | model | improvement vs MTA |
|---|---|---|---|---|---|
| 1 | 491,448 | 74.1 | 71.1 | 61.9 | 16% |
| 2 | 458,508 | 89.2 | 86.7 | 72.4 | 19% |
| 3 | 169,990 | 88.4 | 84.6 | 73.5 | 17% |
| 4 | 246,120 | 109.5 | 108.6 | 98.2 | 10% |
| 5 | 163,081 | 95.9 | 94.8 | 78.9 | 18% |
| 6 | 416,834 | 80.9 | 77.4 | 65.8 | 19% |
| 6X | 42,291 | 59.2 | 57.0 | 51.0 | 14% |
| 7 | 336,276 | 87.4 | 83.6 | 55.0 | 37% |
| 7X | 20,780 | 61.7 | 64.4 | 50.0 | 19% |
| GS | 14,155 | 13.6 | 13.2 | 12.0 | 12% |

## By direction
| direction | n | MTA | MTA+fixed | model | improvement vs MTA |
|---|---|---|---|---|---|
| 0 (northbound) | 1,125,915 | 80.6 | 78.2 | 66.2 | 18% |
| 1 (southbound) | 1,233,568 | 90.2 | 87.1 | 71.2 | 21% |

## Normal vs disrupted conditions
Condition = how far off the MTA was on this line's departures in the 15 minutes before the prediction (known at prediction time).
| condition | n | MTA | MTA+fixed | model | improvement vs MTA |
|---|---|---|---|---|---|
| normal (< 1 min) | 1,968,608 | 77.5 | 75.3 | 63.6 | 18% |
| elevated (1-2 min) | 306,929 | 117.8 | 112.2 | 89.0 | 24% |
| disrupted (recent errors > 2 min) | 82,260 | 161.0 | 154.7 | 119.9 | 26% |
| no recent info | 1,686 | 67.0 | 69.8 | 60.9 | 9% |

## When the MTA was badly wrong (after the fact)
| MTA outcome | n | MTA | MTA+fixed | model | improvement vs MTA |
|---|---|---|---|---|---|
| MTA off by <= 3 min | 2,062,691 | 53.9 | 52.4 | 43.8 | 19% |
| MTA off by > 3 min | 296,792 | 305.8 | 295.1 | 242.7 | 21% |

## Rider-level measures
- Model closer than the MTA on **65%** of individual predictions; MTA closer on 35%; tied on 0%.
- Off by more than 2 minutes: MTA **22.4%**, model **16.5%**.
- Off by more than 5 minutes: MTA 4.61%, model 3.14%.
- Median error: MTA 50 s, model 37 s.
- Overall improvement over MTA: 16.8 s MAE (95% CI 16.3 to 17.3, resampling trips; does not capture day-to-day variation).

## Ablations: what each input contributes
Each variant is retrained from scratch without the listed inputs. A big increase in error means that input matters.
| variant | test MAE | vs full model |
|---|---|---|
| full model (as reported above) | 68.8 | +0.0 |
| without stop_id | 73.4 | +4.5 |
| without recent errors | 70.1 | +1.3 |
| without train position (stops_away, veh_age_s, veh_status) | 74.1 | +5.2 |
| MTA alone | 85.6 | +16.8 |
