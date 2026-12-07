import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "models"))
from asof import rolling_available


class AvailabilityTests(unittest.TestCase):
    def test_delayed_and_expired_reports(self):
        mean, n = rolling_available(np.array([99, 100, 139, 140, 200]),
                                    np.array([100, 90, 150]),
                                    np.array([140, 195, 145]),
                                    np.array([9, -4, 21]), window_s=100)
        np.testing.assert_array_equal(n, [0, 0, 0, 1, 1])
        np.testing.assert_allclose(mean, [np.nan, np.nan, np.nan, 9, 21])

    def test_randomized_against_direct_filter(self):
        rng = np.random.default_rng(7)
        event = rng.integers(0, 800, 100)
        ready = event + rng.integers(-10, 140, 100)
        error = rng.normal(size=100)
        snap = rng.integers(0, 900, 80)
        mean, n = rolling_available(snap, event, ready, error, window_s=100)
        for i, now in enumerate(snap):
            keep = (ready <= now) & (event <= now) & (event > now - 100)
            self.assertEqual(n[i], keep.sum())
            np.testing.assert_allclose(mean[i], error[keep].mean() if keep.any() else np.nan)


if __name__ == "__main__":
    unittest.main()
