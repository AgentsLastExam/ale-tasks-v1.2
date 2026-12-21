"""Offline regression checks. TASK_ASSET_ROOT may point to the original task's assets."""

import os
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np

import score_outputs as scorer


ROOT = Path(os.environ.get("TASK_ASSET_ROOT", Path(__file__).resolve().parents[1]))
REFERENCE = ROOT / "tests/assets/reference_nuclei.csv"
METADATA = REFERENCE.with_name("Translocation_doses_and_controls.csv")
NULL_ANSWER = {"minimum_dose": None, "positive_percentage": None}


def output(case):
    return next((ROOT / "calibration" / case / "assets").rglob("answer.json")).parent


class ScoringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = output("reference_tables")
        cls.answer = scorer._read_answer(cls.path / "answer.json")
        cls.tables = {name: scorer._read_table(cls.path / name) for name in scorer.CSV_NAMES}
        cls.positives = [row["ObjectNumber"] for row in cls.tables["Nuclei.csv"][1]
                         if row["ImageNumber"] == "17" and float(row["Math_IntensityRatio"]) > 4]

    def altered(self, transform, answer=None):
        def read(path):
            header, rows = self.tables[path.name]
            changed = [transform(path.name, row) for row in rows]
            return header, [row for row in changed if row is not None]

        with patch.object(scorer, "_read_table", read), patch.object(scorer, "_read_answer", return_value=answer or self.answer):
            return scorer.score(self.path, REFERENCE, METADATA)

    def test_complete_panels(self):
        for case, dose in [("reference_tables", 20), ("alt_zero_based_imagenumber", 20),
                           ("alt_cells_15px_dose10", 10), ("alt_no_dose_null_answer", None)]:
            with self.subTest(case=case):
                result = scorer.score(output(case), REFERENCE, METADATA)
                self.assertEqual(result["reward"], 1)
                self.assertEqual((result["expected"] or NULL_ANSWER)["minimum_dose"], dose)
                self.assertEqual(len(result["well_support"]), 26)
                self.assertGreater(result["grounding"]["margins"]["within_well_rank_corr"], 0)

    def test_missing_or_truncated_qualifying_well(self):
        for keep, answer, reason in [(None, NULL_ANSWER, "missing wells"),
                                     (self.positives[0], {"minimum_dose": 20, "positive_percentage": 1}, "insufficient")]:
            with self.subTest(keep=keep):
                result = self.altered(lambda name, row: row if row["ImageNumber"] != "17"
                                      or row["ObjectNumber"] == keep else None, answer)
                self.assertEqual(result["reward"], 0)
                self.assertIn(reason, result["reason"])
                self.assertIn("E09", result["reason"])
                self.assertNotIn("expected", result)

    def test_missing_means_are_not_support(self):
        column = scorer._gfp_column("Cytoplasm.csv", self.tables["Cytoplasm.csv"][0])

        def omit(name, row):
            if row["ImageNumber"] != "17" or name == "Cells.csv":
                return row
            return {**row, "Math_IntensityRatio": "", **({column: ""} if name == "Cytoplasm.csv" else {})}

        result = self.altered(omit, NULL_ANSWER)
        self.assertEqual(result["reward"], 0)
        self.assertEqual(result["well_support"]["E09"]["supported"], 0)

    def test_localized_ratio_discrepancies(self):
        for count, ratio, answer, reason in [(4, "4", NULL_ANSWER, "different minimum"),
                                             (1, "4", {"minimum_dose": 20, "positive_percentage": 135/166}, "fraction"),
                                             (4, "5", self.answer, "passed")]:
            def edit(name, row):
                if name != "Cells.csv" and row["ImageNumber"] == "17" and row["ObjectNumber"] in self.positives[:count]:
                    return dict(row, Math_IntensityRatio=ratio)
                return row

            with self.subTest(count=count, ratio=ratio):
                result = self.altered(edit, answer)
                self.assertGreaterEqual(result["ratio_consistent_nuclei"], 0.99)
                self.assertIn(reason, result["reason"])
                self.assertEqual(result["reward"], int(reason == "passed"))

    def test_control_boundary_tie_and_absence(self):
        wells = [{"control": 1}, {"control": 0}, {"control": 0.5, "dose": 1, "well": "drug"}]
        image = np.array([0, 0, 1, 2, 2, 2, 2, 2])
        means = np.array([np.nextafter(4., 5.), 4., 4., 5., 5., 5., -5., 10.])
        ratios = scorer._quotients(means, np.array([1, 1, 1, 1, 1, 1, -1, 0]))
        self.assertTrue(np.isnan(ratios[-1]))
        self.assertEqual(scorer._decision(wells, image, ratios, {}, "means"), (1, 0.8))
        ratios[0] = 4.
        with self.assertRaisesRegex(scorer.Fail, "positive-control"):
            scorer._decision(wells, image, ratios, {}, "means")
        ratios[0] = ratios[2] = 5.
        with self.assertRaisesRegex(scorer.Fail, "negative-control"):
            scorer._decision(wells, image, ratios, {}, "means")

    def test_export_cannot_rescue_failed_controls(self):
        wells = scorer._read_wells(METADATA)
        controls = [row for row in self.tables["Nuclei.csv"][1]
                    if wells[int(row["ImageNumber"]) - 1]["control"] == 1]
        ordered = sorted(controls, key=lambda row: float(row["Math_IntensityRatio"]))
        pivot = ordered[len(ordered) // 2]
        factor = 3.999999 / float(pivot["Math_IntensityRatio"])
        column = scorer._gfp_column("Nuclei.csv", self.tables["Nuclei.csv"][0])

        def edit(name, row):
            if name == "Cells.csv":
                return row
            changed = dict(row, Math_IntensityRatio=str(float(row["Math_IntensityRatio"]) * factor))
            if name == "Nuclei.csv":
                changed[column] = str(float(row[column]) * factor)
            if (row["ImageNumber"], row["ObjectNumber"]) == (pivot["ImageNumber"], pivot["ObjectNumber"]):
                changed["Math_IntensityRatio"] = "4.000001"
            return changed

        result = self.altered(edit, NULL_ANSWER)
        self.assertEqual(result["ratio_consistent_nuclei"], 1)
        self.assertGreaterEqual(result["controls"]["positive"]["fraction"], 0.5)
        self.assertLess(result["from_means"]["controls"]["positive"]["fraction"], 0.5)
        self.assertEqual(result["reward"], 0)
        self.assertIn("linked means: pooled positive-control", result["reason"])

    def test_within_tolerance_cannot_change_minimum(self):
        cyto = scorer.Table("Cytoplasm.csv", *self.tables["Cytoplasm.csv"])
        column = scorer._gfp_column("Nuclei.csv", self.tables["Nuclei.csv"][0])

        def change(name, row):
            if name == "Cells.csv" or row["ImageNumber"] != "17" or row["ObjectNumber"] not in self.positives[:4]:
                return row
            changed = dict(row, Math_IntensityRatio="4.0")
            if name == "Nuclei.csv":
                index = cyto.index[17, int(row["ObjectNumber"])]
                changed[column] = str(4.01 * cyto.gfp[index])
            return changed

        result = self.altered(change, NULL_ANSWER)
        self.assertEqual(result["ratio_consistent_nuclei"], 1)
        self.assertEqual(result["reward"], 0)
        self.assertIn("different minimum", result["reason"])

    def test_blank_constant_or_impossible_coefficients(self):
        for value in ("", "0", "1.2"):
            def edit(name, row):
                return {key: value if key.startswith("Correlation_Correlation_") else val for key, val in row.items()}

            with self.subTest(value=value):
                result = self.altered(edit)
                self.assertEqual(result["reward"], 0.976667)

    def test_centroids(self):
        result = scorer.score(output("run_luna_envfix"), REFERENCE, METADATA)
        self.assertEqual(result["reward"], 0.941667)
        for name in ("Cells.csv", "Cytoplasm.csv"):
            details = result["structure"][name]["measurements"]["Location_"]
            self.assertEqual(details["coincident_nucleus_share"], 1)
            self.assertEqual(details["nonintegral_pixel_sums"], 4258)
        blank = self.altered(lambda name, row: dict(row, Location_Center_X="") if name == "Cells.csv" else row)
        self.assertEqual(blank["reward"], 0.953333)

    def test_symmetric_centroids_with_pixel_area(self):
        row = {"ImageNumber": "1", "ObjectNumber": "1", "Location_Center_X": "20.5", "Location_Center_Y": "10"}
        nucleus = dict(row, Intensity_MeanIntensity_GFP="30", Math_IntensityRatio="3")
        nuclei = scorer.Table("Nuclei.csv", list(nucleus), [nucleus])
        for area, credited in [("120", True), ("121", False), ("", False)]:
            cell = dict(row, AreaShape_Area=area)
            cells = scorer.Table("Cells.csv", list(cell), [cell])
            self.assertEqual(scorer._locations(cells, nuclei, np.array([True]))["credited"], credited)

    def test_scale_and_signed_measurement_diagnostics(self):
        def scale(name, row):
            if name == "Cells.csv":
                return row
            column = scorer._gfp_column(name, self.tables[name][0])
            return {**row, column: str(100 * float(row[column]))}

        result = self.altered(scale)
        self.assertEqual(result["reward"], 1)
        self.assertAlmostEqual(result["scale_diagnostics"]["median_nuclear_reference_factor"], 100)
        self.assertAlmostEqual(result["scale_diagnostics"]["median_relative_nuclear_to_cytoplasm_gain"], 1)
        for case, signed, positive, negative in [("alt_background_subtracted", 4, 1386, 14),
                                                 ("alt_background_over_subtracted", 16, 1331, 40)]:
            with self.subTest(case=case):
                result = scorer.score(output(case), REFERENCE, METADATA)
                self.assertEqual(result["reward"], 1)
                diagnostics = result["scale_diagnostics"]
                self.assertEqual(diagnostics["positive_with_negative_means"], signed)
                self.assertEqual(sum(well["positive_with_negative_means"] for well in diagnostics["by_well"].values()), signed)
                self.assertEqual(result["controls"], result["from_means"]["controls"])
                self.assertEqual(result["controls"]["positive"]["positive"], positive)
                self.assertEqual(result["controls"]["negative"]["positive"], negative)

    def test_local_scale_shift_visible_despite_unchanged_pooled_median(self):
        column = scorer._gfp_column("Nuclei.csv", self.tables["Nuclei.csv"][0])

        def scale(name, row):
            if row["ImageNumber"] != "17" or name == "Cells.csv":
                return row
            changed = dict(row, Math_IntensityRatio=str(0.9 * float(row["Math_IntensityRatio"])))
            if name == "Nuclei.csv":
                changed[column] = str(0.9 * float(row[column]))
            return changed

        result = self.altered(scale, NULL_ANSWER)
        diagnostics = result["scale_diagnostics"]
        self.assertAlmostEqual(diagnostics["median_relative_nuclear_to_cytoplasm_gain"], 1)
        self.assertAlmostEqual(diagnostics["by_well"]["E09"]["median_relative_factor"], 0.9)
        self.assertEqual(result["from_means"]["series"]["E09"]["positive"], 120)
        self.assertIsNone(result["from_means"]["expected"])

    def test_occasional_coincidence_and_undefined_correlation(self):
        first = self.tables["Nuclei.csv"][1][0]

        def edit(name, row):
            if row["ObjectNumber"] == first["ObjectNumber"] and row["ImageNumber"] == first["ImageNumber"]:
                return {**row, **{key: first[key] for key in ("Location_Center_X", "Location_Center_Y")},
                        **{key: "NaN" for key in row if key.startswith("Correlation_")}}
            return row

        self.assertEqual(self.altered(edit)["reward"], 1)

    def test_error_attribution(self):
        self.assertEqual(scorer.score(output("nonfinite_imagenumber"), REFERENCE, METADATA)["reward"], 0)
        with self.assertRaises(FileNotFoundError):
            scorer.score(self.path, REFERENCE.with_name("absent.csv"), METADATA)
        with patch.object(scorer, "_read_wells", return_value=[]), self.assertRaises(ValueError):
            scorer.score(self.path, REFERENCE, METADATA)


if __name__ == "__main__":
    unittest.main()
