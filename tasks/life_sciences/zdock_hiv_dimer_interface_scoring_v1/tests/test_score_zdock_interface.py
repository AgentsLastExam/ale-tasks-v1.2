"""Data-free regressions for the CSV grading rules."""

import csv
import io
import unittest

import score_zdock_interface as grading


def table(rows):
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, grading.REQUIRED_COLUMNS)
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


class ScoreTests(unittest.TestCase):
    def setUp(self):
        self.rows = []
        for rank in range(1, 11):
            shift = 0.00008 if rank == 2 else 0.04 * (rank - 1)
            self.rows.append({
                "Pose Rank (ZDOCK)": rank, "Final Rank": rank,
                "Overlap Score": 0.71499, "Fnat": round(0.62499 - shift, 5),
                "IRMSD": 2.59501, "Final Score": round(0.4750918 - shift / 2, 7),
            })
        self.reference = grading.load_reference(table(self.rows))

    def check(self, expected):
        result = grading.evaluate(table(self.rows).encode(), self.reference)
        self.assertEqual(result["reward"], expected, result["failures"])
        return result

    def test_independent_rounding_and_exact_ranks(self):
        for row in self.rows:
            for field in grading.TOLERANCES:
                row[field] = f"{row[field]:.2f}"
        self.assertAlmostEqual(self.check(1)["diagnostics"]["max_formula_residual"], 0.009)
        self.assertEqual(self.rows[0]["Final Score"], self.rows[1]["Final Score"])
        self.rows[0]["Final Rank"], self.rows[1]["Final Rank"] = 2, 1
        self.assertEqual(self.check(0)["failure_count"], 2)

    def test_mixed_precision_and_equivalent_number_formats(self):
        self.rows[1].update({"Final Score": "4.80000e-1", "IRMSD": "2.6"})
        self.rows.reverse()
        self.check(1)

    def test_precise_offset_within_reference_band_only_fails_formula(self):
        for row in self.rows:
            row["Final Score"] += 0.002
        result = self.check(0)
        self.assertEqual(result["failure_count"], 10)
        self.assertEqual(result["diagnostics"]["matching_rows"]["formula"], 0)
        self.assertEqual(result["diagnostics"]["matching_rows"]["Final Score"], 10)

    def test_incorrect_weight_despite_correct_order(self):
        for row in self.rows:
            row["Final Score"] -= 0.05 * row["Fnat"]
        matches = self.check(0)["diagnostics"]["matching_rows"]
        self.assertEqual(matches["Final Rank"], 10)
        self.assertEqual(matches["formula"], 0)

    def test_metric_boundary_with_consistent_scores(self):
        row = self.rows[-1]
        for field, weight in [("Overlap Score", 0.3), ("Fnat", 0.5), ("IRMSD", -0.02)]:
            for offset, expected in [(0.00501, 1), (0.00502, 0)]:
                with self.subTest(field=field, offset=offset):
                    self.rows[-1] = {**row, field: row[field] + offset,
                                     "Final Score": row["Final Score"] + weight * offset}
                    result = self.check(expected)
                    self.assertEqual(result["failure_count"], 1 - expected)
                    self.assertEqual(result["diagnostics"]["matching_rows"]["formula"], 10)

    def test_invalid_component_not_counted_as_formula_match(self):
        self.rows[0]["Fnat"] = "NaN"
        self.assertEqual(self.check(0)["diagnostics"]["matching_rows"]["formula"], 9)

    def test_inconsistent_reference_is_a_verifier_error(self):
        self.rows[0]["Final Score"] += 0.05
        with self.assertRaises(grading.ReferenceUnusable):
            grading.load_reference(table(self.rows))


if __name__ == "__main__":
    unittest.main()
