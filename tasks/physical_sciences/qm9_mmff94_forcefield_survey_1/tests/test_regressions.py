"""Offline grading regressions. Judge responses are fixtures, not model evaluations."""

import json
import os
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import verify


class SurveyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(os.environ.get("QM9_TEST_REFERENCE", verify.REFERENCE))
        cls.first, cls.second, cls.pes, cls.report = verify.check_reference(cls.root)
        cls.analysis = verify.load_json(cls.root / "phase3_scaffold_analysis.json")
        cls.index = verify.MoleculeIndex(cls.second)

    def setUp(self):
        self.judge = self.enterContext(patch.object(verify, "judge", side_effect=AssertionError("unexpected Judge call")))

    def third(self, report):
        return verify.score_phase3(report, self.analysis, self.index, self.second)

    def fifth(self, report, second=None, pes=None):
        return verify.score_phase5(report, self.report, len(self.first), pes or self.pes,
                                   second or self.second, self.second)

    def test_csv_equivalence_and_wrong_join(self):
        first = [dict(row, SMILES=verify.canon(row["SMILES"])) for row in reversed(self.first)]
        self.assertEqual(verify.score_phase1(first, self.first).frac(), 1)
        self.assertEqual(verify.score_phase2(self.second, self.second, first).frac(), 1)
        wrong = [dict(row, Molecule_ID=other["Molecule_ID"]) for row, other in zip(self.second, reversed(self.second))]
        self.assertLess(verify.score_phase2(wrong, self.second, first).frac(), 0.1)
        duplicate = first + [dict(first[0], Molecule_ID=f"dsgdb9nsd_{first[0]['Molecule_ID']}")]
        self.assertEqual(verify.score_phase1(duplicate, self.first).points["candidate_coverage"], 0)
        self.assertEqual(verify.score_phase1(self.first[:10], self.first).frac(), 0)

    def test_distance_direction_and_class_arithmetic(self):
        reflected = [dict(row, RDKit_Dist_A=2 * float(row["QM9_Dist_A"]) - float(row["RDKit_Dist_A"]))
                     for row in self.first]
        self.assertEqual(verify.score_phase1(reflected, self.first).points["rdkit_distance_and_discrepancy"], 0)
        row = dict(QM9_Dist_A=4, Global_Min_Dist_A=4.5, Residual_Discrepancy_A=0.5, Classification=verify.GENUINE)
        self.assertTrue(verify.classified(row))
        self.assertFalse(verify.classified(dict(row, Classification=verify.ARTIFACT)))
        self.assertFalse(verify.classified(dict(row, Global_Min_Dist_A=4.4)))

    def test_missing_non_top_energies(self):
        worst = {self.index.by_rank[rank] for rank in range(1, 6)}
        rows = [row if int(row["Molecule_ID"]) in worst else dict(row, Global_Min_Energy_kcal="")
                for row in self.second]
        checks = verify.score_phase2(rows, self.second, self.first)
        self.assertEqual(checks.points["top5_Global_Min_Energy_kcal"], 1)
        self.assertEqual(checks.details["paired_minimum"]["matched"], 5)
        self.assertLess(checks.frac(), 0.75)

    def test_memberships_and_tables(self):
        report = deepcopy(self.analysis)
        block = report["scaffold_analysis"]
        table = block["scaffold_stats_by_mean_discrepancy"]
        block["scaffold_stats_by_mean_discrepancy"] = [dict(row, scaffold=key) for key, row in table.items()]
        for row in report["all_genuine_failures"]:
            row["functional_groups"].reverse()
            row["smiles"] = verify.canon(row["smiles"])
        self.assertEqual(self.third(report).frac(), 1)
        winner = block["most_affected_scaffold"]
        block["scaffold_stats_by_mean_discrepancy"] = {winner: table[winner]}
        for row in block["functional_group_stats"].values():
            row["min_discrepancy"] = row["max_discrepancy"] = row["mean_discrepancy"]
        for row in report["all_genuine_failures"]:
            row["functional_groups"] = []
        checks = self.third(report)
        self.assertEqual(checks.points["individual_assignments"], 0)
        self.assertLess(checks.points["scaffold_stats_by_mean_discrepancy"], 0.51)
        self.assertLess(checks.points["functional_group_stats"], 0.6)

    def test_mispaired_ranked_values(self):
        report = deepcopy(self.analysis)
        first, second = report["top5_worst_molecules"][:2]
        first["smiles"], second["smiles"] = second["smiles"], first["smiles"]
        self.assertAlmostEqual(self.third(report).points["joint_top5_records"], 1.2)

    def test_baseline_error_vs_wrong_relaxation(self):
        report, rows = deepcopy(self.report), deepcopy(self.second)
        char = report["top5_characterization"]
        char.pop("failure_mode_distinction")
        entry = char["molecules"][0]
        row = verify.by_id(rows)[int(entry["molecule_id"])]
        row["Global_Min_Energy_kcal"] = float(row["Global_Min_Energy_kcal"]) + 0.7
        self.assertEqual(self.fifth(report, rows).points["energy_ok"], 0.8)
        entry["qm9_relaxed_energy_above_global_min"] -= 0.7
        checks = self.fifth(report, rows)
        self.assertEqual(checks.points["energy_ok"], 1)
        self.assertFalse(checks.details["relaxations"][str(entry["molecule_id"])]["offset_within_tolerance"])
        self.assertEqual(checks.points["interpretation"], 0)

    def test_duplicate_summary_or_wrong_pes_id(self):
        report, pes = deepcopy(self.report), deepcopy(self.pes)
        report["top5_characterization"].pop("failure_mode_distinction")
        verify.phase4_data(pes["rank_1"])["molecule_id"] = 1
        self.assertEqual(self.fifth(report, pes=pes).points["top5_pes_summary_numeric_match"], 0)
        report["top5_pes_summary"][4] = report["top5_pes_summary"][0]
        self.assertEqual(self.fifth(report).points["top5_pes_summary_numeric_match"], 0)

    def test_relaxation_precision_and_unrelaxed_values(self):
        report = deepcopy(self.report)
        char = report["top5_characterization"]
        char.pop("failure_mode_distinction")
        entries = char["molecules"]
        distance = "qm9_relaxed_heteroatom_distance"
        gap = "qm9_relaxed_energy_above_global_min"
        for row in entries:
            row[distance] = round(row[distance] + 2e-5, 6)
            row[gap] = round(row[gap], 6)
        valid = self.fifth(report)
        self.assertEqual((valid.points["distance_ok"], valid.points["energy_ok"]), (1, 1))
        closest = min(entries, key=lambda row: abs(row[gap]))
        closest[gap] = -closest[gap]
        self.assertEqual(self.fifth(report).points["energy_ok"], 0.8)
        sources = verify.by_id(self.second)
        for row in entries:
            row[distance] = sources[int(row["molecule_id"])]["QM9_Dist_A"]
            row[gap] = 0
        copied = self.fifth(report)
        self.assertEqual((copied.points["distance_ok"], copied.points["energy_ok"]), (0, 0))
        self.assertEqual(copied.points["mode_ok"], 1)

    def test_interpretation_evidence_and_verdicts(self):
        report = deepcopy(self.report)
        texts = ["All five keep the separation within 0.04 Å. The sampled folds are favored by 0.02–3.83 "
                 "kcal/mol; one coordinate cannot establish stationarity, nor can a finite MMFF search "
                 "establish quantum ordering.", "All five distort by >0.5 Å and relax below the sampled energies."]
        self.judge.side_effect = None
        for text, correct in zip(texts, (True, False)):
            report["top5_characterization"]["failure_mode_distinction"] = text
            self.judge.return_value = {"comparison": {"met": correct, "evidence": text},
                                       "scope": {"met": True, "evidence": "test"}}
            self.assertEqual(self.fifth(report).points["interpretation"], 2 if correct else 0)
            packet = json.loads(self.judge.call_args.kwargs["reference"])
            self.assertEqual(packet["failure_mode_distinction"], text)
            self.assertTrue(all(row["signed_gap"] > 0 and row["absolute_shift"] < 0.04
                                for row in packet["measurements"]))
        self.judge.side_effect = RuntimeError("service unavailable")
        with self.assertRaises(RuntimeError):
            self.fifth(report)

    def test_plot_evidence_with_optional_grid(self):
        pes = deepcopy(self.pes)
        pes["rank_1"] = {"data": pes["rank_1"]["data"]}
        pes["rank_2"]["scan_distances"].reverse()
        self.judge.side_effect = None
        self.judge.return_value = {key: {"curve": key != "rank_3", "qm9_marker": key != "rank_4", "evidence": key}
                                   for key in verify.RANK_KEYS}
        checks = verify.score_phase4(pes, self.pes, self.root, self.second)
        self.assertEqual(checks.frac(), 48 / 50)
        self.assertEqual(checks.details["rank_2_optional_scan"]["status"], "invalid grid or energies")
        packet = json.loads(self.judge.call_args.kwargs["reference"])
        self.assertEqual(len(packet["rank_1"]["reference_curve"]), 56)
        self.assertNotIn("reported_curve", packet["rank_1"])
        self.assertEqual(len(self.judge.call_args.kwargs["files"]), 5)

    def test_skip_log_and_missing_primary(self):
        with tempfile.TemporaryDirectory() as scratch:
            directory = Path(scratch)
            candidate = {"Molecule_ID": 5}
            log = directory / "phase1_skipped.csv"
            log.write_text("Molecule_ID,reason\n2,embedding failed\n")
            self.assertEqual(verify.skipped_diagnostic(directory, [candidate])["status"], "well formed")
            log.write_text("Molecule_ID,reason\n5,\n")
            self.assertEqual(verify.skipped_diagnostic(directory, [candidate])["also_candidates"], 1)
            self.assertEqual(verify.score(directory, self.root)["reward"], 0)


if __name__ == "__main__":
    unittest.main()
