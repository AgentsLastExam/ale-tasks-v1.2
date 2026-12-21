"""Offline regressions for the output checks; no simulation or asset access."""

import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import score_outputs as scorer
from public_model import Simulation


def report(r2, rmse, std, count=1264325):
    return f"R2 = {r2}\nRMSE = {rmse} minutes\nstd(sim-real) = {std}\nTotal passengers = {count}\n"


class ReportTests(unittest.TestCase):
    base_20261203 = {
        "R2": 0.7807544553755854, "RMSE": 7.1926111195409295,
        "std(sim-real)": 7.184156719660861, "Total passengers": 1264325,
    }
    base_20261120 = {
        "R2": 0.7806895915881302, "RMSE": 7.1936750077452425,
        "std(sim-real)": 7.185158996331658, "Total passengers": 1264325,
    }

    def mismatch(self, text, metrics):
        return scorer._report_mismatch(scorer._parse_validation_report(text), metrics)

    def test_distinct_and_identical_rounded_statistics(self):
        correct = report("0.78", "7.19", "7.18")
        equal = report("0.78", "7.19", "7.19")
        self.assertIsNone(self.mismatch(correct, self.base_20261203))
        self.assertEqual(self.mismatch(equal, self.base_20261203)["metric"], "std(sim-real)")
        self.assertIsNone(self.mismatch(equal, self.base_20261120))
        self.assertEqual(self.mismatch(correct + equal, self.base_20261203)["metric_line"], 2)

    def test_other_seed_and_printed_precision(self):
        rounded = report("0.781", "719.3e-2", "7.184")
        self.assertIsNone(self.mismatch(rounded, self.base_20261203))
        self.assertEqual(self.mismatch(rounded, self.base_20261120)["metric"], "RMSE")
        precise = report("0.780754", "7.192611", "7.184157")
        self.assertIsNone(self.mismatch(precise, self.base_20261203))
        self.assertEqual(self.mismatch(precise.replace("7.192611", "7.192612"),
                                       self.base_20261203)["metric"], "RMSE")

    def test_omitted_zeros_and_truncation(self):
        metrics = dict(self.base_20261203, RMSE=7.195444)
        for value in ("7.20", "7.2"):
            text = report("0.78", value, "7.18")
            self.assertIsNone(self.mismatch(text, metrics))
            self.assertEqual(self.mismatch(text, self.base_20261203)["metric"], "RMSE")
        self.assertEqual(self.mismatch(report("0.78", "7.19", "7.18"), metrics)["metric"], "RMSE")

    def test_units_and_repeats(self):
        valid = report("0.78", "7.19", "7.18 minutes (population, ddof=0)")
        for label in ("min", "MINS", "(minutes)", "minute (completed trips)"):
            self.assertIsNone(self.mismatch(valid + f"RMSE = 7.19 {label}", self.base_20261203))
        for bad in ("RMSE = 7.19 seconds", "RMSE = 7.19", "std(sim-real) = 7.18 s"):
            with self.assertRaisesRegex(ValueError, "minutes"):
                scorer._parse_validation_report(valid + bad)


class BundleTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.rows = [
            [str(index), "origin", "dest", 10, 21, 0, 20, 11, 10] for index in range(4)
        ]
        simulation = Simulation(
            [(str(index), "origin", "dest", 10, 20) for index in range(5)],
            [21, 21, 21, 21, None], [0] * 5, {},
        )
        self.enterContext(patch.object(scorer, "check_model_inputs"))
        self.enterContext(patch.object(scorer, "simulate_scenario", return_value=simulation))
        self.report = report("0.00", "1.00", "0.00", 4)
        self.write_bundle(self.root, self.rows)

    def write_bundle(self, directory, rows):
        directory.mkdir(exist_ok=True)
        (directory / "simulation_manifest.json").write_text(
            json.dumps({"contract_version": scorer.CONTRACT_VERSION, "seed": 42}), encoding="utf-8-sig"
        )
        (directory / "validation_report.txt").write_text(self.report, encoding="utf-8-sig")
        with (directory / "passenger_records.csv").open("w", encoding="utf-8-sig", newline="") as handle:
            csv.writer(handle).writerows([scorer.OUTPUT_COLUMNS, *rows])

    def scores(self):
        return scorer.score_scenarios(output_root=self.root, input_dir=self.root)

    def test_independent_credit_and_row_counts(self):
        results = self.scores()
        self.assertEqual(results["base"].score, 1)
        self.assertEqual(results["congested"].reason, "missing_file")
        self.rows[1][4] += 1
        self.write_bundle(self.root / "congested", self.rows)
        result = self.scores()["congested"]
        self.assertEqual((result.score, result.details["row_counts"]["matching_trips"]), (0, 3))
        self.rows[2][5] += 1
        self.rows[2][6] += 1
        self.rows[3][0] = "4"
        self.write_bundle(self.root / "congested", self.rows + [self.rows[0]])
        results = self.scores()
        self.assertEqual((results["base"].score, results["congested"].score), (1, 0))
        self.assertEqual(results["congested"].reason, "model_mismatch")
        self.assertEqual(results["congested"].details["row_counts"], {
            "expected_trips": 4, "submitted_rows": 5, "matching_trips": 1,
            "missing_trips": 1, "unexpected_rows": 1, "duplicate_rows": 1,
            "label_mismatches": 1, "model_mismatches": 2,
        })

    def test_missing_and_duplicate_are_each_fatal(self):
        for rows, reason in ((self.rows[:-1], "missing_completed_trips"),
                             (self.rows + [self.rows[0]], "duplicate_trip_key")):
            self.write_bundle(self.root, rows)
            result = self.scores()["base"]
            self.assertEqual((result.score, result.reason), (0, reason))

    def test_exact_integer_fields_and_count(self):
        self.rows[0][3:] = ["1e1", "21.000", "0.0", "2.0e1", "110e-1", "10"]
        self.report = report("0.00", "1.00", "0.00", "40.000e-1")
        self.write_bundle(self.root, self.rows)
        self.assertEqual(self.scores()["base"].score, 1)
        directory = self.root / "congested"
        for bad in ("21.0000000000000001", "2.10000000000000001e1", "21.5", "21e"):
            self.rows[0][4] = bad
            self.write_bundle(directory, self.rows)
            results = self.scores()
            self.assertEqual((results["base"].score, results["congested"].score), (1, 0))
            self.assertEqual(results["congested"].reason, "csv_parse_error")
        self.rows[0][4] = 21
        self.report += "Total passengers = 4.0000000000000001\n"
        self.write_bundle(directory, self.rows)
        self.assertEqual(self.scores()["congested"].reason, "metadata_parse_error")

    def test_equivalent_bundles_without_source(self):
        directory = self.root / "congested"
        self.write_bundle(directory, self.rows[::-1])
        self.assertEqual([result.score for result in self.scores().values()], [1, 1])
        self.rows[0][5] += 1
        self.write_bundle(directory, self.rows)
        self.assertEqual([result.score for result in self.scores().values()], [1, 0])

    def test_bad_report_preserves_other_scenario(self):
        self.write_bundle(self.root / "congested", self.rows)
        path = self.root / "validation_report.txt"
        path.write_text(self.report.replace("1.00", "1.0001"), encoding="utf-8")
        results = self.scores()
        self.assertEqual((results["base"].score, results["congested"].score), (0, 1))
        self.assertEqual(results["base"].details["row_counts"]["matching_trips"], 4)
        for text, encoding in ((self.report, "utf-16"), (self.report.replace("minutes", "seconds"), "utf-8")):
            path.write_text(text, encoding=encoding)
            self.assertEqual(self.scores()["base"].reason, "metadata_parse_error")


if __name__ == "__main__":
    unittest.main()
