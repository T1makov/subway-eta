"""Point-in-time rolling aggregates for newly available observations."""
import numpy as np


def rolling_available(snap, event, ready, error, window_s=900):
    """Mean/count with ready <= snap and snap-window < event <= snap."""
    ready = np.maximum(ready, event)
    expiry = np.maximum(ready, event + window_s)

    def prefix(times):
        order = np.argsort(times, kind="stable")
        counts = np.searchsorted(times[order], snap, side="right")
        sums = np.concatenate([[0.0], np.cumsum(error[order], dtype=np.float64)])
        return counts, sums[counts]

    started, added = prefix(ready)
    finished, removed = prefix(expiry)
    n = started - finished
    mean = np.divide(added - removed, n, out=np.full(len(snap), np.nan), where=n > 0)
    return mean, n
