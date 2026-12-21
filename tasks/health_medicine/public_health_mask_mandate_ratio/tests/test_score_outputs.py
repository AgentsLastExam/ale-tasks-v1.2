import json
import unittest

from score_outputs import score_submission


class ScoreDiagnosticsTest(unittest.TestCase):
    def setUp(self):
        self.reference = {
            "n_pairs": 12, "n_unique_counties": 19,
            "ratio_week2": 0.9412, "ratio_week4": 0.82,
            "ratio_week6": 0.77, "ratio_avg_6wk": 0.89,
            "ci_week2": [0.873, 1.0146],
            "ci_week4": [0.74, 0.91], "ci_week6": [0.67, 0.88],
        }

    def score(self, **changes):
        report = score_submission(self.reference | changes, self.reference)
        json.dumps(report, allow_nan=False)
        return report

    def test_exact_and_near_results_tie_but_errors_differ(self):
        exact = self.score()
        near = self.score(ratio_week2=0.941200003, ci_week4=[0.740000001, 0.91])
        self.assertEqual(exact["score"], 1)
        self.assertEqual(exact["max_abs_error"], 0)
        self.assertEqual(near["score"], 1)
        self.assertAlmostEqual(near["max_abs_error"], 3e-9, delta=1e-15)
        self.assertEqual(near["estimates"]["ratio_week2"]["abs_error"], near["max_abs_error"])
        lower, upper = near["estimates"]["ci_week4"]["abs_error"]
        self.assertAlmostEqual(lower, 1e-9, delta=1e-15)
        self.assertEqual(upper, 0)

    def test_small_upper_bound_error_can_fail_two_decimal_rule(self):
        report = self.score(ci_week2=[0.873, 1.0151])
        self.assertEqual(report["score"], 6 / 7)
        interval = report["estimates"]["ci_week2"]
        self.assertFalse(interval["match"])
        self.assertEqual(interval["abs_error"], [0, report["max_abs_error"]])
        self.assertAlmostEqual(report["max_abs_error"], 0.0005)

    def test_three_decimal_cutoff_is_inclusive(self):
        self.assertEqual(self.score(ratio_week2=0.9424)["score"], 1)
        report = self.score(ratio_week2=0.9432)
        self.assertEqual(report["score"], 6 / 7)
        self.assertAlmostEqual(report["max_abs_error"], 0.002)

    def test_invalid_values_do_not_look_like_zero_error(self):
        report = self.score(ratio_week6="0.77", ci_week4=[0.74, float("nan")], ci_week2=[])
        self.assertEqual(report["score"], 4 / 7)
        self.assertIsNone(report["max_abs_error"])
        self.assertIsNone(report["estimates"]["ratio_week6"]["abs_error"])
        self.assertEqual(report["estimates"]["ci_week4"]["abs_error"], [0, None])
        self.assertEqual(report["estimates"]["ci_week2"]["abs_error"], [None, None])

    def test_failed_gates_do_not_report_estimate_errors(self):
        for report in (self.score(n_pairs=11), self.score(extra=1)):
            self.assertEqual(report["score"], 0)
            self.assertNotIn("max_abs_error", report)
            self.assertNotIn("estimates", report)
