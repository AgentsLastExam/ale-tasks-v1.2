"""Offline regressions using the verifier's reference data, not solver programs."""

import io
import json
import math
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

import score_american_option_outputs as scorer


REFERENCE_DIR = Path(__file__).parent / "assets"
CURVE = "exercise_boundary_tier2.npy"


class SeededOutputs(unittest.TestCase):
    def setUp(self):
        self.reference = {name: (REFERENCE_DIR / name).read_bytes() for name in scorer.REQUIRED_REFERENCE_FILES}
        self.results = json.loads(self.reference["results.json"])
        self.boundary = np.load(io.BytesIO(self.reference[CURVE]), allow_pickle=False)
        self.boundary[self.boundary == 0] = np.nan

    def score(self, expected):
        buffer = io.BytesIO()
        np.save(buffer, self.boundary, allow_pickle=False)
        report = scorer.score_submission({"results.json": json.dumps(self.results).encode(),
                                          CURVE: buffer.getvalue()}, self.reference)
        self.assertEqual(report.score, expected, report.to_dict())
        json.dumps(report.to_dict(), allow_nan=False)
        return report

    def test_rounded_sample_se_and_missing_tier(self):
        for label, (european, american, se) in scorer.SCALARS.items():
            tier = self.results[label]
            count = tier["n_paths"]
            tier[se] *= math.sqrt(count / (count - 1))
            for key in (se, european, american):
                tier[key] = round(tier[key], 4)
        report = self.score(1)
        self.assertEqual(report.tier2.metrics["boundary_common"], 97)
        self.assertEqual(report.tier3.metrics["vegas_frozen_max_relative_error"], 0)
        self.results["tier3"] = None
        self.score(0.5)

    def test_antithetic_se_uses_pair_count(self):
        tier = self.results["tier1"]
        tier.update(mc_price=5.56109442, mc_stderr=0.02094871)
        self.assertEqual(self.score(1).tier1.metrics["independent_observations"], 50000)
        tier["mc_stderr"] /= math.sqrt(2)
        self.assertFalse(self.score(0).tier1.passed)

    def test_same_path_discount_on_either_premium_basis(self):
        tier = self.results["tier2"]
        tier["early_exercise_premium"] = tier["american_put_price"] - tier["bs_european_put"]
        self.score(1)
        tier["european_mc_from_paths"] *= math.exp(0.05)
        self.assertIn("european_mc_from_paths", self.score(0).tier2.reason)
        tier["early_exercise_premium"] = tier["american_put_price"] - tier["european_mc_from_paths"]
        self.assertIn("european_mc_from_paths", self.score(0).tier2.reason)

    def test_basket_terminal_discount(self):
        tier = self.results["tier3"]
        tier["european_basket_put_mc"] *= math.exp(0.05)
        tier["early_exercise_premium"] = tier["american_basket_put_price"] - tier["european_basket_put_mc"]
        self.assertIn("european_basket_put_mc", self.score(0.5).tier3.reason)

    def test_plausible_but_wrong_dispersion(self):
        for label, key, expected in (("tier1", "mc_stderr", 0), ("tier2", "american_put_se", 0),
                                     ("tier3", "american_basket_put_se", 0.5)):
            with self.subTest(label=label):
                original = self.results[label][key]
                self.results[label][key] = original * 1.1
                self.assertFalse(getattr(self.score(expected), label).passed)
                self.results[label][key] = original

    def test_draw_orders_are_per_tier_not_per_statistic(self):
        step = json.loads(Path(__file__).with_name("step_major.json").read_text())
        self.results["tier3"] = step["tier3"]
        self.score(1)
        self.results["tier2"]["american_put_se"] = step["tier2"]["american_put_se"]
        self.assertIn("american_put_se", self.score(0).tier2.reason)

    def test_fixed_stop_tolerance_applies_to_each_greek(self):
        tier = self.results["tier3"]
        for greek in ("deltas", "vegas"):
            for index, original in enumerate(tier[greek]):
                with self.subTest(greek=greek, index=index):
                    tier[greek][index] = original * 1.001
                    self.score(1)
                    tier[greek][index] = original * 0.99899
                    failure = self.score(0.5).tier3
                    self.assertIn(f"{greek}[{index}]", failure.reason)
                    self.assertIn("fixed-stop", failure.reason)
                    self.assertAlmostEqual(failure.metrics[f"{greek}_frozen_max_relative_error"], 0.00101)
                    tier[greek][index] = original

    def test_greeks_must_match_basket_draw_order(self):
        path = self.results["tier3"]
        step = json.loads(Path(__file__).with_name("step_major.json").read_text())["tier3"]
        for pricing, other in ((path, step), (step, path)):
            tier = self.results["tier3"] = dict(pricing)
            for greek in ("deltas", "vegas"):
                tier[greek] = [round(value, 5) for value in pricing[greek]]
            self.score(1)
            for key in ("deltas", "vegas", "weighted_delta_sum"):
                tier[key] = other[key]
            self.assertIn("fixed-stop", self.score(0.5).tier3.reason)

    def test_boundary_needs_matching_dates_and_values(self):
        self.boundary = np.append(self.boundary[1:], np.nan)
        self.results["tier2"]["exercise_boundary_sample"] = [
            round(value, 2) if np.isfinite(value) else None for value in self.boundary[::10]
        ]
        self.assertEqual(self.score(1).tier2.metrics["boundary_dates"], "1-100")
        self.boundary[21] += 0.50
        self.assertIn("exercise profile", self.score(0).tier2.reason)
        self.boundary[21] = np.nan
        self.assertIn("no-exercise dates", self.score(0).tier2.reason)

    def test_bad_submission_is_not_bad_verification(self):
        for data in ({}, {"results.json": b"[]"}, {**self.reference, CURVE: b"bad"}):
            self.assertEqual(scorer.score_submission(data, self.reference).score, 0)
        for reference in ({}, {**self.reference, "results.json": b"{}"},
                          {**self.reference, CURVE: b"bad"}):
            with self.assertRaises(ValueError):
                scorer.score_submission({}, reference)
        with patch.object(scorer, "_check_validation", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                scorer.score_submission(self.reference, self.reference)


if __name__ == "__main__":
    unittest.main()
