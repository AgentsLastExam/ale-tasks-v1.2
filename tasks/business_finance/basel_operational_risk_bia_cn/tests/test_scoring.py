"""Offline regressions. BIA_TEST_REFERENCE can point to a local reference copy."""

import csv
from unittest.mock import Mock
import json
from itertools import permutations
import os
from pathlib import Path
import shutil
import tempfile
import tomllib
import unittest
from xml.etree import ElementTree
import zipfile

from audit import DECISIONS, STATEMENT_MILLIONS, TOTALS, YEARS
from score_outputs import CLASSIFIED_COLUMNS, score


TASK = Path(__file__).resolve().parents[1]
REFERENCE = Path(os.environ.get("BIA_TEST_REFERENCE", TASK / "tests/assets/reference"))
LOG = tomllib.loads((TASK / "task.toml").read_text())["solution"]["env"]["BIA_REFERENCE_LOG"]


def accepted():
    # Synthetic judge extraction for the fixed test log, never for arbitrary prose.
    ref = json.loads((REFERENCE / "gold_capital_calculation.json").read_text())
    return {"evidence": "Test log", **dict.fromkeys(DECISIONS, True),
            **{k: ref[k] for k in TOTALS}, **ref["gross_income_years"]}


def review_fixture(kind, name, *, prompt, output_schema):
    if json.dumps(LOG, ensure_ascii=False) in prompt:
        return accepted()
    from orbit_verify import judge
    assert kind == "llm"
    return judge("llm", name, prompt=prompt, output_schema=output_schema)


semantic = unittest.skipUnless(os.getenv("BIA_TEST_JUDGE"), "requires a live Orbit Judge")


class ScoringTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(folder.cleanup)
        self.output = Path(folder.name)
        self.log = self.output / "execution_log.txt"
        self.log.write_text(LOG)
        self.register = self.output / "classified_events.csv"
        self.capital = self.output / "capital_calculation.json"
        for path in (self.register, self.capital):
            shutil.copyfile(REFERENCE / ("gold_" + path.name), path)
        with self.register.open(encoding="utf-8-sig") as stream:
            self.rows = list(csv.DictReader(stream))
        self.figures = json.loads(self.capital.read_text())

    def check(self, reward):
        report = score(self.output, REFERENCE, judge=review_fixture)
        json.dumps(report, allow_nan=False)
        self.assertEqual(report["score"], reward, (report["failed_checks"], report["audit_errors"]))
        return report

    def save_rows(self):
        with self.register.open("w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.DictWriter(stream, fieldnames=CLASSIFIED_COLUMNS)
            writer.writeheader()
            writer.writerows(self.rows)

    def test_statement_snapshot(self):
        with zipfile.ZipFile(TASK / "environment/overrides/input/capital_calculation_params.xlsx") as book:
            sheet = ElementTree.fromstring(book.read("xl/worksheets/sheet2.xml"))
            params = ElementTree.fromstring(book.read("xl/worksheets/sheet1.xml"))
            self.assertEqual(float(params.findtext(".//{*}c[@r='B2']/{*}v")), self.figures["alpha_coefficient"])
        values = {
            int(row.get("r")): tuple(int(cell.findtext("{*}v")) for cell in list(row)[-3:])
            for row in sheet.findall(".//{*}row")[2:]
        }
        self.assertEqual(values, {row: tuple(value * 1_000_000 for value in amounts)
                                  for row, amounts in STATEMENT_MILLIONS.items()})
        self.assertEqual(self.check(1)["category_margin"], 6)

    def test_incomplete_labels(self):
        for column in CLASSIFIED_COLUMNS[1:3]:
            original = self.rows[0][column]
            for bad in ("", "  ", "X"):
                with self.subTest(column=column, bad=bad):
                    self.rows[0][column] = bad
                    self.save_rows()
                    result = self.check(0)
                    self.assertEqual(result["complete_label_pairs"], 59)
                    self.assertIn("register_complete", result["failed_checks"])
            self.rows[0][column] = original

    def test_accuracy_boundaries(self):
        for column, prefix in zip(CLASSIFIED_COLUMNS[1:3], ("el", "bl")):
            for row in self.rows[:6]:
                row[column] = " " + prefix + ("2" if row[column].endswith("1") else "1") + " "
        self.save_rows()
        report = self.check(1)
        self.assertEqual((report["category_margin"], report["business_line_margin"]), (0, 0))
        for column, prefix, gate in zip(CLASSIFIED_COLUMNS[1:3], ("EL", "BL"),
                                        ("category_accuracy", "business_line_accuracy")):
            original = self.rows[6][column]
            self.rows[6][column] = prefix + ("2" if original.endswith("1") else "1")
            self.save_rows()
            self.assertEqual(self.check(0)["failed_checks"], [gate])
            self.rows[6][column] = original

    def test_disputed_readings_still_count_as_disagreements(self):
        by_id = {row["Event_ID"]: row for row in self.rows}
        original = by_id["OR050"]["Loss_Event_Category"]
        for number in range(1, 6):
            row = by_id[f"OR{number:03d}"]
            row["Loss_Event_Category"] = "EL1" if row["Loss_Event_Category"] != "EL1" else "EL2"
        self.save_rows()
        self.assertEqual(self.check(1)["category_correct"], 55)
        by_id["OR050"]["Loss_Event_Category"] = "EL6"
        self.save_rows()
        self.assertEqual(self.check(1)["category_correct"], 54)
        by_id["OR058"]["Loss_Event_Category"] = "EL2"
        self.save_rows()
        failure = self.check(0)
        self.assertEqual(failure["category_correct"], 53)
        self.assertEqual(failure["failed_checks"], ["category_accuracy"])
        by_id["OR050"]["Loss_Event_Category"] = original
        self.save_rows()
        self.assertEqual(self.check(1)["category_correct"], 54)

    def test_structured_failure_never_depends_on_judge(self):
        self.register.unlink()
        callback = Mock(side_effect=AssertionError("unexpected call"))
        self.assertFalse(score(self.output, REFERENCE, judge=callback)["pass_fail"])
        callback.assert_not_called()

    def test_split_and_numeric_cross_check(self):
        valid = accepted()
        for invalid in (dict(valid, statement_bridge=False), dict(valid, **{"2023": 0}),
                        dict(valid, number_of_years=2), dict(valid, calculation_consistent=False),
                        dict(valid, average_annual_gi_cny=None)):
            for tie_vote, result in ((valid, 1), (invalid, 0)):
                callback = Mock(side_effect=[valid, invalid, tie_vote])
                report = score(self.output, REFERENCE, judge=callback)
                self.assertEqual(report["score"], result)
                self.assertEqual(callback.call_count, 3)

    def test_malformed_and_unavailable_judge(self):
        for callback, exc in [(Mock(return_value={}), ValueError),
                              (Mock(side_effect=TimeoutError()), TimeoutError)]:
            with self.assertRaises(exc):
                score(self.output, REFERENCE, judge=callback)

    @semantic
    def test_rule_evidence(self):
        sources, event_rule, line_rule, *figures = LOG.splitlines()
        sources = sources.replace(".xlsx", "").replace(".md", "").replace(
            "operational_risk_events", "operational_risk_events (Event_Description_CN)"
        )
        for el_rule, bl_rule, reward in (
            ("", line_rule, 0),
            ("", "BL: match activity in the description to line definitions, then department, then BL5.", 0),
            (event_rule, "", 0),
            (event_rule, "BL: Activity is secondary to department; fallback BL5.", 0),
            (event_rule, "BL: Department is secondary to activity; fallback BL5.", 1),
            ("EL: Event_Description_CN -> Definition", "BL: activity > department > BL5", 1),
            ("Event_Description_CN -> Definition", line_rule, 1),
            ("Match each narrative to a category.", line_rule, 1),
        ):
            with self.subTest(el_rule=el_rule, bl_rule=bl_rule):
                self.log.write_text("\n".join([sources, el_rule, bl_rule, *figures]))
                self.assertEqual(self.check(reward)["failed_checks"], [] if reward else ["audit"])

    @semantic
    def test_alternative_reconciliations(self):
        self.figures["gross_income_years"]["2023"] = 0
        self.figures["alpha_coefficient"] = "15%"
        self.capital.write_text(json.dumps(self.figures))
        self.check(1)
        short = (LOG.splitlines()[0] + "\nEL: Event_Description_CN -> Definition\nBL: 1 > 2 > 3\n"
                 "GI rows: R4 + R7 + R11 + R13 + R14\n"
                 "2021: 2,850,000,000; 2022: 3.12e9; 2023: -456,000,000 (contribution 0)\n"
                 "positive_gi_sum_cny: 5.97e9; number_of_years: 3; alpha_coefficient: 15%\n"
                 "average_annual_gi_cny: 1990000000; or_regulatory_capital_cny: 298500000")
        self.log.write_text(short)
        self.check(1)
        self.log.write_text(short.replace("R4 + R7 + R11", "R5 + R6 + R7 + R10 - R12"))
        self.check(1)
        worked = ("FY2021: 2955000000 - 64000000 - 41000000 = 2850000000\n"
                  "FY2022: 3149000000 - (-18000000) - 47000000 = 3120000000\n"
                  "FY2023: 104000000 - 520000000 - 40000000 = -456000000\n")
        narrative = LOG[:LOG.index("GI rows:")] + worked + LOG[LOG.index("Positive GI sum"):]
        self.log.write_text(narrative)
        self.check(1)
        self.log.write_text(narrative.replace("- (-18000000)", "- 18000000"))
        self.assertEqual(self.check(0)["failed_checks"], ["audit"])

    @semantic
    def test_signed_formula_boundaries(self):
        for formula in ("+R3 − R12 - R16, using signed amounts.", "3-12-16 (statement rows)",
                        "R4+R7+R11+R13+R14 — signed values"):
            self.log.write_text(LOG.replace("R3 - R12 - R16", formula))
            self.check(1)
        for bad in ("R3 - R12 - R1 6", "R3 - R12 - R16.5", "R3 - R12 - R16, plus R5",
                    "R3 - R12 - R16 +", "R3 - R12 - R16\n+ R5", "R3 - R12 - R16. GI rows: R4+R5"):
            self.log.write_text(LOG.replace("R3 - R12 - R16", bad))
            self.assertEqual(self.check(0)["failed_checks"], ["audit"])

    @semantic
    def test_labelled_statement_rows(self):
        for formula, score_expected in (
            ("Gross income = R3 (operating) - R12 (disposals) - R16 (insurance)", 1),
            ("FY2021–FY2023 GI = R4 (interest) + R7 (fees) + R11 (trading) + "
             "R13 (fair-value change) + R14 (FX). Excluded: R12 (gains/losses), R15/R16 (insurance)", 1),
            ("Operating R3 + sales R12 + insurance R16, with signs: R3 - R12 - R16 "
             "(R12 is excluded as disposals; R16 is excluded as insurance). No R17-R22 deductions.", 1),
            ("Operating R3 + sales R12 + insurance R16, with signs: R3 + R12 - R16", 0),
            ("Operating R3 + sales R13 + insurance R16, with signs: R3 - R12 - R16", 0),
            ("R3 - R12 - R16 (R12 is excluded; R3 is excluded)", 0),
            ("R3 (operating) + R12 (disposals) - R16", 0),
            ("R3 (operating) - R12 (disposals)", 0),
            ("R3 (operating + R5) - R12 - R16", 0),
            ("R3 - R12 - R16. Excluded: R3 (operating)", 0),
            ("R3 - R12 - R16. Excluded: R12 (disposals + R5)", 0),
        ):
            with self.subTest(formula=formula):
                self.log.write_text(LOG.replace("R3 - R12 - R16", formula))
                self.assertEqual(self.check(score_expected)["failed_checks"], [] if score_expected else ["audit"])

    @semantic
    def test_statement_legend_and_operations(self):
        for note, expected in (
            ("(starting with R3 excluding R12 and R16)", 1),
            ("(R3 not excluded; R16 is excluded from R3)", 1),
            ("(worksheet legend; R3 operating subtotal; R12 sales excluded; R16 premiums excluded)", 1),
            ("(R3 = 营业收入; R12 = debt disposals; R16 = insurance). R17-R22 are expenses.", 1),
            (", see R3 for operating income and R12/R16 for the adjustments", 1),
            ("(R3 operating subtotal excluded; R12 sales; R16 insurance)", 0),
            ("(worksheet legend; include fees + R7)", 0),
            ("(worksheet legend; adjustment -R7)", 0),
            ("(worksheet legend; GI rows: R4 + R11)", 0),
        ):
            with self.subTest(note=note):
                self.log.write_text(LOG.replace("R3 - R12 - R16", "R3 - R12 - R16 " + note))
                self.assertEqual(self.check(expected)["failed_checks"], [] if expected else ["audit"])

    @semantic
    def test_independent_annual_equations(self):
        # The total may appear first, last, or between two independent derivations.
        adjusted = "3,149,000,000 - (-18,000,000) - 47,000,000"
        components = "2690000000 + 438000000 + 26000000 - 12000000 - 22000000"
        total = "3120000000"
        for a, b, c in permutations((adjusted, components, total)):
            for expr in (f"{a} = {b} = {c}", f"{a} = {b} (= {c})", f"{a} = {b}\n(= {c})"):
                with self.subTest(expr=expr):
                    log = LOG.replace("2022: " + total, "FY2022: " + expr)
                    self.log.write_text(log)
                    self.check(1)
                    # Neither the correct result nor another correct bridge can mask an error.
                    for claim, wrong in (("18,000,000", "19,000,000"), ("26000000", "2600000"),
                                         (total, "3000000000"), (total, "NaN")):
                        self.log.write_text(log.replace(claim, wrong, 1))
                        self.assertEqual(self.check(0)["failed_checks"], ["audit"])

    @semantic
    def test_worked_amounts_without_row_list(self):
        log = LOG.replace("GI rows: R3 - R12 - R16\n", "")
        for year, expr in (
            ("2021", "2955000000 - 64000000 - 41000000"),
            ("2022", "3149000000 - (-18000000) - 47000000"),
            ("2023", "104000000 - 520000000 - 40000000"),
        ):
            log = log.replace(year + ": ", year + " subtotal: " + expr + " = ")
        self.log.write_text(log)
        self.check(1)
        self.log.write_text(log.replace("520000000", "52000000"))
        self.assertEqual(self.check(0)["failed_checks"], ["audit"])

    @semantic
    def test_positive_income_formula(self):
        for expression, score_expected in (
            ("max(0, -456,000,000) + MAX(2,850,000,000, 0) + max(0,3120000000)", 1),
            ("3.12e9+max(-4.56e8,0)+2.85e9", 1),
            ("max(2.85e9,0) + 3120000000 + 0", 1),
            ("2.85e9 + 3.12e9 + max(-450000000,0)", 0),
            ("2.85e9 + 3.12e9 + max(-456000000,1)", 0),
            ("2.85e9 + 3.12e9 + max(-456000000,0) + max(0,-456000000)", 0),
            ("2.85e9 + max(-456000000,0)", 0),
            ("2.85e9 + 3.12e9 - max(-456000000,0)", 0),
            ("2.85e9 + 3.12e9 + max(-456000000,0", 0),
            ("2.85e9 + 3.12e9 + max(NaN,0)", 0),
            ("2.85e9 + 3.12e9 + max(0,-1e400)", 0),
        ):
            with self.subTest(expression=expression):
                log = LOG.replace("2850000000 + 3120000000 + 0", expression)
                self.log.write_text(log)
                self.assertEqual(self.check(score_expected)["failed_checks"], [] if score_expected else ["audit"])
                if score_expected:
                    self.log.write_text(log.replace("= 5970000000", "= 5900000000", 1))
                    self.assertEqual(self.check(0)["failed_checks"], ["audit"])

    @semantic
    def test_incomplete_and_contradictory_audit(self):
        self.figures["gross_income_years"]["2023"] = 0
        self.capital.write_text(json.dumps(self.figures))
        variants = ["Done", "", LOG + "\nCapital: 12", LOG + "\nFY2023: 0",
                    LOG + "\nCapital: NaN", LOG + "\nCapital = 0.15 / 1990000000 = 298500000"]
        for before, after in (
            ("business_line_policy.md", ""), (LOG.splitlines()[1], ""),
            (LOG.splitlines()[2], "BL: 2 -> 1 -> 3"), (LOG.splitlines()[3], ""),
            ("- R12", "+ R12"), ("-456000000", "0"), ("-456000000", "-450000000"),
            ("-456000000", "-456000000 (contribution -456000000)"),
            ("+ 0 =", "- 456000000 ="), (" / 3", " / 2"), ("0.15 x", "0.12 x"),
        ):
            variants.append(LOG.replace(before, after))
        for index, variant in enumerate(variants):
            with self.subTest(index=index):
                self.log.write_text(variant)
                self.assertEqual(self.check(0)["failed_checks"], ["audit"])

    def test_invalid_submission_preserves_diagnostics(self):
        for invalid in ("NaN", "Infinity", "-Infinity", "1e400", None):
            self.figures["or_regulatory_capital_cny"] = invalid
            self.capital.write_text(json.dumps(self.figures))
            self.assertFalse(self.check(0)["capital_correct"])
        self.capital.unlink()
        self.assertEqual(self.check(0)["category_correct"], 60)

    def test_reconciliation_tolerance(self):
        self.figures["gross_income_years"]["2021"] += 100
        self.capital.write_text(json.dumps(self.figures))
        self.check(1)
        self.figures["gross_income_years"]["2021"] += 1
        self.capital.write_text(json.dumps(self.figures))
        self.assertIn("intermediates", self.check(0)["failed_checks"])
        self.figures["gross_income_years"]["2021"] -= 101
        self.figures["positive_gi_sum_cny"] *= 1.0009
        self.figures["average_annual_gi_cny"] *= 0.9991
        self.capital.write_text(json.dumps(self.figures))
        self.assertIn("JSON totals do not reconcile", self.check(0)["audit_errors"])

    def test_broken_references_are_not_candidate_zeros(self):
        damaged = self.output / "reference"
        damaged.mkdir()
        for name in ("gold_classified_events.csv", "gold_capital_calculation.json", "capital_calculation_params.xlsx"):
            shutil.copyfile(REFERENCE / name, damaged / name)
        for path in damaged.iterdir():
            with self.subTest(name=path.name):
                path.write_text("broken")
                with self.assertRaises((ValueError, zipfile.BadZipFile)):
                    score(self.output, damaged)
                shutil.copyfile(REFERENCE / path.name, path)
        with self.assertRaises(FileNotFoundError):
            score(self.output, REFERENCE, damaged / "missing.xlsx")


if __name__ == "__main__":
    unittest.main()
