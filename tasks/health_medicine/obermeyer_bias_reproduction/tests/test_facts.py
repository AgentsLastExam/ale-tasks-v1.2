"""Offline checks for descriptive risk strata and the separate program selection rule."""

import unittest

import numpy as np
import pandas as pd

from facts import _by_bins, _percentile_deciles
from scoring import Cohort


class RiskTies(unittest.TestCase):
    def setUp(self):
        # Ranks 2 and 3 average to 2.5, exactly 10% of 25.
        self.risk = pd.Series([0, 1, 1, *range(2, 24)], index=range(100, 125))

    def test_boundary_and_last_bin(self):
        for method, expected in (("average", [2, 2]), ("first", [1, 2]),
                                 ("min", [1, 1]), ("max", [2, 2])):
            with self.subTest(method=method):
                bins = _percentile_deciles(self.risk, method)
                self.assertEqual(bins.loc[[101, 102]].tolist(), expected)
                self.assertEqual(bins.min(), 1)
                self.assertEqual(bins.max(), 10)

    def test_counts_and_means_use_the_same_tie_rule(self):
        frame = pd.DataFrame({"race": ["white", "black", "white", "black"] + ["white"] * 21,
                              "burden": [0, 2, 3, 6] + [0] * 21}, index=self.risk.index)
        for method, count, mean in (("average", 2, 4), ("first", 1, 6)):
            bins = _percentile_deciles(self.risk, method)
            rows = _by_bins(frame, bins, "burden", 3, "black_minus_white")["bins"]
            self.assertEqual(sum(r["n_black"] + r["n_white"] for r in rows), 25)
            second = rows[1]
            self.assertEqual((second["n_black"], second["black_mean"]), (count, mean))
            self.assertEqual((second["n_white"], second["white_mean"]), (1, 3))

    def test_program_cutoff_still_prefers_smaller_id(self):
        cohort = Cohort.__new__(Cohort)
        cohort.pid = np.array([7, 5, 9])
        self.assertEqual(cohort.top(np.array([4, 4, 2]), np.arange(3), 1).tolist(), [1])
