# Frozen point-in-time models

These are the two LightGBM models behind the forward test in [`results/forward/`](../forward/). They were trained once with `./run_v0.sh`, using the revised pipeline that only gives the model recent-error features that had already appeared in the feed. They have not been retrained or edited since.

| file | target | trees | trained (UTC) |
|---|---|---:|---|
| `v0_departure_model.txt` | departure | 1919 | 2026-12-07 21:21 |
| `v0_arrival_model.txt` | arrival | 1995 | 2026-12-07 21:31 |

Both models were trained on data through 2026-12-02 (New York date), with early stopping on 2026-12-03. Check the hashes with `shasum -a 256 -c SHA256SUMS`.

The `*_summary.json` files are written by the training script. They list Dec 4–6 as test days because those were the only later days that existed at training time. Nothing in the summaries was used to pick a model.
