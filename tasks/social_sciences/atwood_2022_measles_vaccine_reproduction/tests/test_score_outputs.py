"""Offline report-contract regressions with fictitious coefficients, not the task gold."""

import csv
import json
import tempfile
import unittest
from pathlib import Path

from score_outputs import MATCH_COLUMNS, ORACLE_FILE, OUTCOMES, TASK_ID, score


class ReportTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.paper = dict(task_id=TASK_ID, table_id="Table 2", row_label="Vaccination effect", coefficients=[])
        self.code = dict(task_id=TASK_ID, coefficients=[])
        self.verdict = dict(task_id=TASK_ID, matched=6, total=6, match_rate=1, verdict="fully_reproducible")
        self.repairs = dict(task_id=TASK_ID, repairs=[])
        self.oracle = dict(task_id=TASK_ID, coefficients=[])
        self.rows = []
        self.log = "Ran replicate.R translating Table2.do on raw_data/; used outcome-specific complete cases.\n"
        for index, name in enumerate(OUTCOMES):
            whole = index < 2
            display = f"{1200 + index:,}" if whole else f"−0.{index}300"
            printed = float(display.replace(",", "").replace("−", "-"))
            value = printed + (0.237456789 if whole else 0.000032789)
            decimals = 0 if whole else 4
            self.paper["coefficients"].append(dict(outcome=name, paper_estimate_display=display,
                                                   paper_estimate=printed, paper_estimate_decimals=decimals))
            self.code["coefficients"].append(dict(outcome=name, code_estimate=value,
                                                  source_file="do_files/Table2.do", source_line=24))
            self.oracle["coefficients"].append(dict(outcome=name, tolerance=0.01 if whole else 2e-6,
                                                    variants=dict(double=value, stata_float=value + 1e-8)))
            self.rows.append(dict(outcome=name, paper_value=display, code_value=value, decimals=decimals,
                                  rounded_code_value=printed, is_match=True,
                                  source_file="Replication_Files/do_files/Table2.do", source_line=""))
            self.log += f"{name}: {value}\n"
        self.write_json("gold_paper_coefficients.json", self.paper)
        self.write_json("gold_verdict.json", self.verdict)
        self.write_json(ORACLE_FILE, self.oracle)

    def write_json(self, name, payload):
        (self.folder / name).write_text(json.dumps(payload), encoding="utf-8")

    def evaluate(self, expected, error=None):
        self.write_json("paper_coefficients.json", self.paper)
        self.write_json("code_coefficients.json", self.code)
        self.write_json("repair_log.json", self.repairs)
        self.write_json("verdict.json", self.verdict)
        (self.folder / "execution_log.txt").write_text(self.log, encoding="utf-8")
        with (self.folder / "coefficient_matches.csv").open("w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.DictWriter(stream, MATCH_COLUMNS)
            writer.writeheader()
            writer.writerows(self.rows)
        report = score(self.folder, self.folder)
        json.dumps(report, allow_nan=False)
        self.assertEqual(report["score"], expected, report["errors"])
        if error:
            self.assertIn(error, "\n".join(report["errors"]))
        return report

    def test_valid_short_exports(self):
        self.evaluate(1)
        for index, row in enumerate(self.rows):
            row["code_value"] = format(row["code_value"], ".2f" if index < 2 else ".6f").replace("-", "−")
        self.code["coefficients"][0].update(source_file="output/replicate.R", source_line=None)
        self.rows[0]["source_file"] = "./replicate.R"
        self.paper["coefficients"][0]["paper_estimate_display"] = "1\u202f200"
        self.repairs["repairs"].append(dict(type="path_repair", file="master.do", description="Rebased input paths"))
        self.rows.reverse()
        self.evaluate(1)

    def test_csv_estimate_is_not_just_the_rounded_value(self):
        for bad in ("", "NaN", "Infinity", 1200, 1200.237456, -1200.24, self.rows[1]["code_value"]):
            with self.subTest(bad=bad):
                self.rows[0]["code_value"] = bad
                report = self.evaluate(0, "code_value")
                self.assertEqual(report["oracle_match_accuracy"], 1)
                self.assertFalse(report["details"][0]["csv_code_agrees"])

    def test_source_and_display(self):
        del self.code["coefficients"][0]["source_file"]
        self.evaluate(0, "source_file")
        self.code["coefficients"][0]["source_file"] = "Table2.do"
        self.rows[0]["source_line"] = 25
        self.evaluate(0, "source_line")
        self.rows[0]["source_line"] = 24
        self.rows[0]["source_file"] = "AppendixTable2.do"
        self.evaluate(0, "source_file")
        self.rows[0]["source_file"] = "Table2.do"
        for display in ("0.2300", "−0.23", "−0.23000"):
            self.paper["coefficients"][2]["paper_estimate_display"] = display
            self.evaluate(0, "display")

    def test_schema_and_identifiers(self):
        for payload, key, bad in (
            (self.paper, "row_label", "Control mean"), (self.paper, "table_id", "Table 3"),
            (self.paper["coefficients"][0], "paper_estimate_decimals", 1),
            (self.verdict, "matched", 6.9), (self.verdict, "match_rate", True),
            (self.code["coefficients"][0], "code_estimate", str(self.rows[0]["code_value"])),
            (self.repairs, "repairs", [{}]),
            (self.repairs, "repairs", [dict(type="path_repair", file="master.do", description=" ")]),
            (self.repairs, "repairs", [dict(type="model_change", file="master.do", description="Changed controls")]),
        ):
            with self.subTest(key=key):
                original = payload[key]
                payload[key] = bad
                self.evaluate(0)
                payload[key] = original
        self.repairs = []
        self.evaluate(0, "repair_log.json")

    def test_extra_and_duplicate_outcomes(self):
        for payload in (self.paper, self.code):
            items = payload["coefficients"]
            items.append(dict(items[0], outcome="Other"))
            self.evaluate(0, "six task.json outcomes")
            items[-1] = items[0]
            self.evaluate(0, "duplicate outcome")
            items.pop()

    def test_execution_record(self):
        original = self.log
        for bad in ("done", original.replace("Table2.do", "Table3.do"),
                    original.replace("raw_data/", "paper.pdf"), original.replace("Poverty: -", "Poverty: +")):
            self.log = bad
            self.evaluate(0, "execution_log.txt")

    def test_log_requires_run_context(self):
        results = self.log.split("\n", 1)[1]
        for context in ("", "Ran replicate.R", "Used outcome-specific complete cases",
                        "Implementation: TODO\nSamples: N/A"):
            with self.subTest(context=context):
                self.log = f"raw_data/ Table2.do\n{context}\n{results}"
                self.evaluate(0, "execution_log.txt")
        self.log = ("raw_data/ Table2.do\nImplementation: cell-level cross-products in Julia\n"
                    "Samples: eligible rows with observed covariates per outcome\n" + results)
        self.evaluate(1)

    def test_log_checks_reported_estimate_not_diagnostics(self):
        value = self.rows[0]["code_value"]
        original = self.log
        for suffix in (f"Income: code=42 check={value}", f"Income: beta=NaN SE={value}",
                       f"Income: code={value}e+", f"Income: paper estimate={value} code=42",
                       "Income: 42", "Final Income: 42", f"Final Income: 42\nFinal Income: {value}"):
            with self.subTest(suffix=suffix):
                self.log = original + suffix
                report = self.evaluate(0, "execution_log.txt")
                self.assertEqual(report["logged_estimate_agreement"], 5 / 6)
                self.assertEqual(report["oracle_match_accuracy"], 1)
        self.log = original + f"Trial Income: code=42\nFinal Income: {value:.2f}\n"
        self.evaluate(1)
        self.log = original + f"Outcome Paper Code Rounded\nIncome 1,200 {value} 1200\nIncome: beta=42"
        self.evaluate(1)
        self.log = original + f"Income: paper estimate=1200 code={value} rounded estimate=1200"
        self.evaluate(1)

    def test_nonfinite_and_missing_candidate(self):
        for value in (float("nan"), float("inf"), "NaN", None):
            self.code["coefficients"][0]["code_estimate"] = value
            self.evaluate(0, "code_coefficients.json")
        self.assertEqual(score(self.folder / "missing", self.folder)["score"], 0)

    def test_broken_private_references_raise(self):
        path = self.folder / ORACLE_FILE
        path.unlink()
        with self.assertRaises(FileNotFoundError):
            score(self.folder, self.folder)
        self.oracle["coefficients"][0]["tolerance"] = -0.01
        self.write_json(ORACLE_FILE, self.oracle)
        with self.assertRaises(ValueError):
            self.evaluate(0)

    def test_paper_copy_fails_independent_gate(self):
        for item, row in zip(self.code["coefficients"], self.rows):
            value = row["rounded_code_value"]
            self.log = self.log.replace(str(item["code_estimate"]), str(value))
            item["code_estimate"] = row["code_value"] = value
        report = self.evaluate(0, "not the computed estimate")
        self.assertEqual(report["code_match_accuracy"], 1)
        self.assertEqual(report["oracle_match_accuracy"], 0)
        self.assertTrue(report["verdict_correct"])


if __name__ == "__main__":
    unittest.main()
