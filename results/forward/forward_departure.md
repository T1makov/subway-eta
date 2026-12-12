# Forward test, target = departure
Frozen model `v0_departure_model.txt` (1919 trees), trained through 2026-12-02. Test days 2026-12-04 .. 2026-12-10 (New York dates), 7,170,468 predictions. Baseline offsets learned on training days only. MAE in seconds.

## Per day
| day | n | MTA | MTA+offset | MTA+station offset | model | model vs MTA | model vs station offset |
|---|---|---|---|---|---|---|---|
| 2026-12-04 | 1,131,020 | 73.5 | 72.7 | 69.8 | 60.8 | 17% | 13% |
| 2026-12-05 | 733,266 | 96.3 | 91.5 | 86.2 | 70.5 | 27% | 18% |
| 2026-12-06 | 661,965 | 93.0 | 89.0 | 84.6 | 69.7 | 25% | 18% |
| 2026-12-07 | 1,204,330 | 79.1 | 77.9 | 74.1 | 65.8 | 17% | 11% |
| 2026-12-08 | 1,218,850 | 71.7 | 71.3 | 67.8 | 58.2 | 19% | 14% |
| 2026-12-09 | 1,242,506 | 71.5 | 70.8 | 67.0 | 57.9 | 19% | 14% |
| 2026-12-10 | 978,531 | 79.9 | 78.6 | 74.9 | 65.8 | 18% | 12% |
| all test days | 7,170,468 | 78.8 | 77.2 | 73.4 | 63.2 | 20% | 14% |
| clean days (2026-12-07 on) | 4,644,217 | 75.3 | 74.4 | 70.7 | 61.7 | 18% | 13% |

## By horizon (minutes ahead)
| horizon | n | MTA | MTA+offset | MTA+station offset | model | model vs MTA | model vs station offset |
|---|---|---|---|---|---|---|---|
| 0-2 | 309,934 | 38.1 | 38.2 | 35.8 | 25.7 | 32% | 28% |
| 2-5 | 730,838 | 46.6 | 46.1 | 42.0 | 32.6 | 30% | 22% |
| 5-10 | 1,243,303 | 62.1 | 61.3 | 56.9 | 47.6 | 23% | 16% |
| 10-20 | 2,458,373 | 82.2 | 80.7 | 77.1 | 66.8 | 19% | 13% |
| 20-30 | 2,427,745 | 98.7 | 96.2 | 92.5 | 81.5 | 17% | 12% |

## By time of day
| time of day | n | MTA | MTA+offset | MTA+station offset | model | model vs MTA | model vs station offset |
|---|---|---|---|---|---|---|---|
| night 0-6 | 864,927 | 97.8 | 95.1 | 91.7 | 74.6 | 24% | 19% |
| AM peak 6-10 | 1,580,112 | 73.0 | 71.9 | 69.0 | 60.9 | 17% | 12% |
| midday 10-16 | 2,143,961 | 83.5 | 81.9 | 77.0 | 66.0 | 21% | 14% |
| PM peak 16-20 | 1,614,950 | 73.5 | 72.1 | 68.9 | 60.7 | 18% | 12% |
| evening 20-24 | 966,518 | 69.7 | 67.9 | 64.3 | 54.6 | 22% | 15% |

## By route
| route | n | MTA | MTA+offset | MTA+station offset | model | model vs MTA | model vs station offset |
|---|---|---|---|---|---|---|---|
| 1 | 1,378,963 | 63.2 | 61.2 | 59.2 | 52.3 | 17% | 12% |
| 2 | 1,316,461 | 85.4 | 84.6 | 81.6 | 69.6 | 18% | 15% |
| 3 | 637,271 | 77.6 | 77.3 | 74.0 | 64.5 | 17% | 13% |
| 4 | 797,889 | 88.3 | 88.7 | 86.6 | 77.0 | 13% | 11% |
| 5 | 633,603 | 93.0 | 92.0 | 85.7 | 76.1 | 18% | 11% |
| 6 | 1,184,985 | 72.0 | 69.5 | 65.8 | 58.2 | 19% | 12% |
| 6X | 160,643 | 70.5 | 67.6 | 62.9 | 59.4 | 16% | 6% |
| 7 | 916,078 | 88.8 | 85.3 | 77.1 | 58.4 | 34% | 24% |
| 7X | 104,898 | 75.2 | 75.4 | 75.7 | 58.7 | 22% | 22% |
| GS | 39,677 | 14.5 | 12.2 | 11.4 | 10.7 | 26% | 6% |

## Normal vs disrupted
| condition | n | MTA | MTA+offset | MTA+station offset | model | model vs MTA | model vs station offset |
|---|---|---|---|---|---|---|---|
| normal (< 1 min) | 6,229,988 | 71.9 | 70.9 | 67.5 | 58.8 | 18% | 13% |
| elevated (1-2 min) | 727,861 | 114.1 | 109.4 | 103.2 | 85.6 | 25% | 17% |
| disrupted (> 2 min) | 205,672 | 161.3 | 155.5 | 149.3 | 118.1 | 27% | 21% |
| no recent info | 6,947 | 74.2 | 74.8 | 76.8 | 67.0 | 10% | 13% |

## Rider-level
- Model closer than the MTA on 63% of predictions (MTA closer on 37%).
- Model closer than MTA+station offset on 60% of predictions.
- Off by > 2 min: MTA 19.6%, station offset 17.6%, model 14.3%.
- Median error: MTA 47 s, station offset 43 s, model 35 s.
- Per-day improvement vs MTA: min 17%, max 27%; vs station offset: min 11%, max 18%.
