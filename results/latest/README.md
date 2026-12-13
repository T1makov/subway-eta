# Latest-data models (live comparison)

Trained with `models/train_latest.py` for the live head-to-head against the frozen Dec 7 models in [`results/frozen_asof/`](../frozen_asof/). Same features, as-of recent-error rule and LightGBM settings as `train_v0.py`. Only the data window differs:

1. train on a 21.5% sample of every New York day from Nov 26 to Dec 11, and use Dec 12 (19 hours) for early stopping to pick the number of trees;
2. refit with that many trees on the same sample plus Dec 12.

| file | target | trees | training rows |
|---|---|---:|---:|
| `v0_departure_model.txt` | departure | 2000 (the cap) | 3,850,591 |
| `v0_arrival_model.txt` | arrival | 1200 | 3,990,294 |

No days are held out. The live test is the test. On the server this variant is called `latest_dec12`. Check the hashes with `shasum -a 256 -c SHA256SUMS`.
