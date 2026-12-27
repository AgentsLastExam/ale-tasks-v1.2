"""Offline regressions. No analysis script or reference assets are needed."""

import io
import json
import random
import unittest
from dataclasses import replace

from PIL import Image

import score_outputs as scorer


class Statistics(unittest.TestCase):
    def setUp(self):
        self.ph = {term: {"chisq": index, "p_value": 0.1 / index}
                   for index, term in enumerate(scorer.TERMS, 1)}
        self.cox = {term: {"hazard_ratio": index, "ci_lower_95": index - 0.5,
                           "ci_upper_95": index + 0.5, "p_value": 0.053 / index}
                    for index, term in enumerate(scorer.TERMS, 1)}
        self.data = {"cohort_summary": {"n_patients": 10, "n_events": 4, "n_kras_high": 5,
                                        "n_kras_low": 5, "median_kras_expression": 20},
                     "log_rank": {"test_statistic": 3.0, "p_value": 0.08},
                     "cox_model": {"coefficients": self.cox}, "ph_test": self.ph}
        ph = {term: {"test_statistic": entry["chisq"], "p_value": entry["p_value"]}
              for term, entry in self.ph.items()}
        self.targets = scorer.load_targets({**self.data, "cox": dict.fromkeys(scorer.TIES, self.cox),
                                            "ph_test": dict.fromkeys(scorer.TIES, ph)})

    def check(self, **changes):
        payload = json.dumps({**self.data, **changes}).encode()
        return scorer.check_results(scorer.parse_results(payload), self.targets)

    def test_named_rows(self):
        for key in ("term", "_row", "model_term", "rn", "fit_component"):
            with self.subTest(key=key):
                rows = [{key: [name], **value} for name, value in self.ph.items()]
                rows.append({key: "GLOBAL", "chisq": 4.0, "p": 0.2})
                self.assertFalse(self.check(ph_test={"table": rows}).problems)
                rows[1]["chisq"] *= 2
                self.assertTrue(self.check(ph_test={"table": rows}).problems)

    def test_other_layouts(self):
        columns = {key: [row[key] for row in self.ph.values()] for key in ("chisq", "p_value")}
        transposed = {key: dict(zip(self.ph, values)) for key, values in columns.items()}
        for ph in (self.ph, {"tests": self.ph}, {"per_variable": self.ph},
                   {"rn": list(self.ph), **columns}, transposed):
            self.assertFalse(self.check(ph_test=ph).problems)
        rows = [{"model_term": term, **entry} for term, entry in self.cox.items()]
        self.assertFalse(self.check(cox_model={"gene": "KRAS", "coefficients": rows}).problems)
        transposed["chisq"]["kras_group"] = 7
        self.assertTrue(self.check(ph_test=transposed).problems)

    def test_repeated_rows_and_conflicting_labels(self):
        rows = [{"rn": name, **entry} for name, entry in self.ph.items()]
        self.assertFalse(self.check(ph_test=rows + [rows[0]]).problems)
        self.assertTrue(self.check(ph_test=rows + [{**rows[0], "p_value": 0.01}]).problems)
        for row in ({**rows[0], "model_term": "age"}, {"model_term": "age", **rows[0]}):
            self.assertTrue(self.check(ph_test=[row, *rows[1:]]).problems)
        self.ph[scorer.TERMS[0]]["rn"] = "age"
        self.assertTrue(self.check().problems)

    def test_duplicate_json_keys(self):
        for value in (0.044, 0.053):
            with self.assertRaisesRegex(scorer.InvalidOutput, "duplicate JSON key"):
                scorer.parse_results(f'{{"row":{{"p":{value},"p":0.053}}}}'.encode())

    def test_synonyms_in_both_directions(self):
        for row in (self.cox[scorer.TERMS[0]], self.data["log_rank"], self.ph[scorer.TERMS[0]]):
            correct = row["p_value"]
            for alias in ("p", "pval_alternative"):
                row[alias] = [str(correct)]
                self.assertFalse(self.check().problems)
                row["p_value"] = 0.044
                self.assertTrue(self.check().problems)
                row["p_value"] = correct
                for wrong in (0.044, None):
                    row[alias] = wrong
                    self.assertTrue(self.check().problems)
                del row[alias]

    def test_distinct_statistics_and_intervals(self):
        self.data["log_rank"]["statistic_name"] = "chisq"
        entry = self.cox[scorer.TERMS[1]]
        entry.update(coef=0.693, z=2.1, log_hr_lower=0.405, adjusted_p_value=0.11,
                     **{"exp(-coef)": 0.5, "ci": [1.5, 2.5]})
        self.assertFalse(self.check(extra=float("nan")).problems)
        entry["ci"][0] = 1.0
        self.assertTrue(self.check().problems)

    def test_non_p_synonyms(self):
        for row, alias, canonical in ((self.cox[scorer.TERMS[1]], "exp(coef)", "hazard_ratio"),
                                       (self.data["log_rank"], "chisq", "test_statistic")):
            row[alias] = row[canonical]
            self.assertFalse(self.check().problems)
            row[alias] *= 2
            self.assertTrue(self.check().problems)
            del row[alias]

    def test_common_fit_including_overlapping_tolerances(self):
        term = scorer.TERMS[0]
        self.targets.ph["breslow"][term]["stat"] *= 2
        self.assertEqual(self.check().compatible_ties, ["efron"])
        self.ph[term]["chisq"] *= 2
        self.assertEqual(self.check().compatible_ties, ["breslow"])
        self.targets.cox["breslow"][term]["hr"] *= 2
        self.assertTrue(self.check().problems)
        self.cox[term]["hazard_ratio"] *= 2
        self.assertFalse(self.check().problems)
        self.data["cox_model"]["ties"] = "efron"
        self.assertTrue(self.check().problems)


class Diagnostics(unittest.TestCase):
    def setUp(self):
        self.row = scorer.Row("case", "TCGA-00-1111-01A", "selected", 1, "low", 365.25, 1, 62, "I", "early")
        self.rows = {"case": self.row, "other": replace(self.row, status=0),
                     "later": replace(self.row, time_days=500), "high": replace(self.row, group="high", status=0)}

    def test_sample_prefix_needs_exact_file(self):
        row = replace(self.row, sample_id=self.row.sample_id[:15])
        self.assertFalse(scorer.compare_cohort({"case": row}, {"case": self.row}))
        row.file_id = "other"
        self.assertTrue(scorer.compare_cohort({"case": row}, {"case": self.row}))

    def test_km_tied_death_and_censor(self):
        self.assertEqual(scorer.km_landmarks(self.rows),
                         {"low": [[365.25, 0.6667], [500, 0.0]], "high": [[365.25, 1.0]]})

    def test_partial_credit(self):
        for syntax, cohort, results, expected in ((False, False, False, 0.875), (True, False, False, 0.925),
                                                  (True, True, False, 0.9625), (True, False, True, 0.9625),
                                                  (True, True, True, 1.0)):
            self.assertEqual(scorer.reward(syntax_ok=syntax, cohort_regenerated=cohort,
                                           results_regenerated=results), expected)

    def test_bad_png_and_noise(self):
        noise = Image.frombytes("RGB", (320, 240), random.Random(4).randbytes(320 * 240 * 3))
        for image, reason in ((noise, "noise"), (Image.new("RGB", noise.size, "white"), "variation")):
            output = io.BytesIO()
            image.save(output, format="PNG")
            with self.assertRaisesRegex(scorer.InvalidOutput, reason):
                scorer.validate_png(output.getvalue())
        with self.assertRaises(scorer.InvalidOutput):
            scorer.validate_png(b"not a plot")


if __name__ == "__main__":
    unittest.main()
