# Forward test, target = arrival
Frozen model `v0_arrival_model.txt` (1995 trees), trained through 2026-12-02. Test days 2026-12-04 .. 2026-12-10 (New York dates), 7,437,088 predictions. Baseline offsets learned on training days only. MAE in seconds.

## Per day
| day | n | MTA | MTA+offset | MTA+station offset | model | model vs MTA | model vs station offset |
|---|---|---|---|---|---|---|---|
| 2026-12-04 | 1,174,289 | 87.4 | 76.0 | 71.4 | 61.0 | 30% | 15% |
| 2026-12-05 | 760,332 | 95.9 | 96.1 | 88.8 | 69.7 | 27% | 21% |
| 2026-12-06 | 687,236 | 95.9 | 94.0 | 87.9 | 70.0 | 27% | 20% |
| 2026-12-07 | 1,248,048 | 91.2 | 81.4 | 76.1 | 65.9 | 28% | 13% |
| 2026-12-08 | 1,264,028 | 87.0 | 74.9 | 69.6 | 58.5 | 33% | 16% |
| 2026-12-09 | 1,288,338 | 86.2 | 74.7 | 69.2 | 58.5 | 32% | 15% |
| 2026-12-10 | 1,014,817 | 91.8 | 82.3 | 77.3 | 66.7 | 27% | 14% |
| all test days | 7,437,088 | 90.0 | 81.1 | 75.6 | 63.5 | 29% | 16% |
| clean days (2026-12-07 on) | 4,815,231 | 88.9 | 78.1 | 72.8 | 62.2 | 30% | 15% |

## By horizon (minutes ahead)
| horizon | n | MTA | MTA+offset | MTA+station offset | model | model vs MTA | model vs station offset |
|---|---|---|---|---|---|---|---|
| 0-2 | 324,757 | 59.3 | 31.8 | 30.3 | 18.4 | 69% | 39% |
| 2-5 | 758,595 | 60.8 | 42.8 | 38.7 | 27.6 | 55% | 29% |
| 5-10 | 1,288,260 | 74.4 | 62.1 | 56.6 | 45.7 | 39% | 19% |
| 10-20 | 2,548,768 | 93.1 | 86.1 | 80.4 | 68.0 | 27% | 15% |
| 20-30 | 2,516,379 | 107.6 | 103.5 | 97.4 | 84.6 | 21% | 13% |

## By time of day
| time of day | n | MTA | MTA+offset | MTA+station offset | model | model vs MTA | model vs station offset |
|---|---|---|---|---|---|---|---|
| night 0-6 | 893,368 | 103.4 | 99.3 | 94.2 | 74.9 | 28% | 21% |
| AM peak 6-10 | 1,637,443 | 86.5 | 75.9 | 71.4 | 61.5 | 29% | 14% |
| midday 10-16 | 2,223,537 | 94.6 | 85.8 | 78.9 | 66.3 | 30% | 16% |
| PM peak 16-20 | 1,677,043 | 85.3 | 75.6 | 71.1 | 60.6 | 29% | 15% |
| evening 20-24 | 1,005,697 | 81.4 | 72.0 | 66.3 | 54.9 | 33% | 17% |

## By route
| route | n | MTA | MTA+offset | MTA+station offset | model | model vs MTA | model vs station offset |
|---|---|---|---|---|---|---|---|
| 1 | 1,418,832 | 74.9 | 66.5 | 62.1 | 53.6 | 28% | 14% |
| 2 | 1,344,160 | 96.3 | 85.8 | 82.7 | 69.0 | 28% | 17% |
| 3 | 657,960 | 93.8 | 81.9 | 77.1 | 65.9 | 30% | 14% |
| 4 | 820,914 | 109.5 | 95.8 | 91.2 | 78.0 | 29% | 15% |
| 5 | 660,434 | 103.0 | 94.4 | 86.4 | 75.3 | 27% | 13% |
| 6 | 1,222,406 | 79.9 | 73.4 | 68.6 | 59.1 | 26% | 14% |
| 6X | 166,665 | 76.8 | 70.7 | 64.9 | 60.1 | 22% | 7% |
| 7 | 963,257 | 88.9 | 85.4 | 77.7 | 58.1 | 35% | 25% |
| 7X | 112,068 | 92.9 | 78.7 | 78.6 | 58.0 | 38% | 26% |
| GS | 70,392 | 108.0 | 83.0 | 31.6 | 18.9 | 83% | 40% |

## Normal vs disrupted
| condition | n | MTA | MTA+offset | MTA+station offset | model | model vs MTA | model vs station offset |
|---|---|---|---|---|---|---|---|
| normal (< 1 min) | 5,927,193 | 86.9 | 79.5 | 74.4 | 62.8 | 28% | 16% |
| elevated (1-2 min) | 1,409,194 | 98.7 | 82.8 | 77.0 | 63.5 | 36% | 17% |
| disrupted (> 2 min) | 94,984 | 153.8 | 153.7 | 131.0 | 103.1 | 33% | 21% |
| no recent info | 5,717 | 113.7 | 102.8 | 91.7 | 81.0 | 29% | 12% |

## Rider-level
- Model closer than the MTA on 68% of predictions (MTA closer on 32%).
- Model closer than MTA+station offset on 62% of predictions.
- Off by > 2 min: MTA 21.9%, station offset 18.2%, model 14.4%.
- Median error: MTA 65 s, station offset 44 s, model 34 s.
- Per-day improvement vs MTA: min 27%, max 33%; vs station offset: min 13%, max 21%.
