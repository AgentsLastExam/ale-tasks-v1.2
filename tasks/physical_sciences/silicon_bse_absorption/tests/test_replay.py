"""Offline regression checks. No QE, BerkeleyGW, or submitted programs are run."""

import itertools
import os
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import numpy as np

import score_silicon_bse as bse
import silicon_gates as gates


CALIBRATION = Path(os.environ.get("SILICON_CALIBRATION", Path(__file__).resolve().parents[1] / "calibration"))
OUTPUT = Path("assets/files/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/output")


def table(output, filename):
    return bse.parse_numeric_table(bse.read_required(output, filename), filename)


class ReplayTests(unittest.TestCase):
    def test_default_and_study(self):
        production = {"prod/absorption.inp": "eqp_co_corrections", "nested/kernel.inp": ""}
        implicit = bse._rerun_pairs(production, 16, 16, [])
        production["prod/absorption.inp"] += "\ndiagonalization"
        self.assertEqual(len(implicit), 1)
        self.assertEqual(implicit, bse._rerun_pairs(production, 16, 16, []))
        for excluded in ("haydock", "lanczos", "noeh_only", "read_eigenvalues", "kernel_scaling 1.5"):
            self.assertFalse(bse._rerun_pairs({**production, "prod/absorption.inp": excluded}, 16, 16, []))
        study = {**production, "trial/absorption.inp": "voigt_broadening", "absorption2.inp": "kernel_scaling 1.5"}
        study["trial/kernel.inp"] = "kernel_scaling 1.5"
        study.update({f"prod/{index}_kernel.inp": "" for index in range(4)})
        pairs = bse._rerun_pairs(study, 16, 16, [])
        self.assertFalse(any(pair[2] == "trial/kernel.inp" for pair in pairs))
        self.assertIn(implicit[0], pairs[4:])
        study["production.txt"] = "\n".join(production)
        self.assertEqual(gates.production_decks(study), production)
        study["production.txt"] += "\nmissing.inp"
        with self.assertRaises(gates.Fail):
            gates.production_decks(study)

    def test_uniform_shift_before_interpolation(self):
        gamma = (0, 0, 0)
        sigma = {"kpoints": {gamma: {(1, 4): (0, 0), (1, 5): (3, 3.75)}}}
        words = gates.bgw_keywords("eqp_corrections\nnumber_cond_bands_fine 1\nnumber_val_bands_fine 1")
        fine = {("eqp.dat", gamma, 1, 5): (3, 3.75), ("eqp_q.dat", gamma, 1, 4): (0, 0)}
        self.assertEqual(bse.optical_corrections(fine, words, sigma, {}), "Gamma scissor")
        fine["eqp.dat", gamma, 1, 5] = (3, 3.68)
        with self.assertRaisesRegex(gates.Fail, "Gamma"):
            bse.optical_corrections(fine, words, sigma, {})
        del fine["eqp_q.dat", gamma, 1, 4]
        with self.assertRaisesRegex(gates.Fail, "incomplete"):
            bse.optical_corrections(fine, words, sigma, {})

    def test_declared_slopes(self):
        gamma, other = (0, 0, 0), (0.5, 0, 0)
        sigma = {"kpoints": {gamma: {(1, 4): (1, 1), (1, 5): (3, 3.75)},
                             other: {(1, 4): (0, -0.05), (1, 5): (4, 4.85)}}}
        fine = {("eqp.dat", other, 1, 5): (3.5, 4.30), ("eqp_q.dat", other, 1, 4): (0.5, 0.475)}
        counts = "number_cond_bands_fine 1\nnumber_val_bands_fine 1\nuse_velocity\n"
        parameters = "0 1 .05 .75 3 .1"
        for declaration in ("cvfit " + parameters, "ecdel 0\ncvfit 0 1 .05 .75 3 0\necdel 1d-1",
                            "ev0 1\nevdel .05\necs .75\nec0 3\necdel .1",
                            "eqp_corrections\n# scissors2eqp: " + parameters):
            deck = counts + declaration
            report = {}
            self.assertEqual(bse.optical_corrections(fine, gates.bgw_keywords(deck), sigma, report, deck),
                             "declared scissor")
            for key in ("evdel", "ecdel"):
                support = report["scissor"][key]
                self.assertLess(support["sloped_rms_ev"], support["rigid_rms_ev"])
        words = gates.bgw_keywords(counts + "cvfit " + parameters)
        with self.assertRaisesRegex(gates.Fail, "dispersion"):
            bse.optical_corrections(fine, words, {"kpoints": {gamma: sigma["kpoints"][gamma]}}, {})
        sigma["kpoints"][other][1, 5] = (4, 4.65)
        with self.assertRaisesRegex(gates.Fail, "ecdel"):
            bse.optical_corrections(fine, words, sigma, {})
        sigma["kpoints"][other][1, 5] = (4, 4.85)
        fine["eqp.dat", other, 1, 5] = (3.5, 4.32)
        with self.assertRaisesRegex(gates.Fail, "declared scissor"):
            bse.optical_corrections(fine, words, sigma, {})
        with self.assertRaisesRegex(gates.Fail, "Gamma"):
            bse.optical_corrections(fine, {**words, "ecs": [".60"]}, sigma, {})

    def test_independent_scissor_source(self):
        lines = ["use_momentum", "number_val_bands_fine 1", "number_cond_bands_fine 1", "cvfit 0 1 0 .75 3 .1"]
        values = bse._scissor_parameters(gates.bgw_keywords("\n".join(lines)))
        attempt = {"qp_source": "declared scissor", "scissor": {"parameters": values}}
        runner = Mock()
        runner._dir.return_value = Path()
        runner.coarse.return_value = (Path(), None, None)
        energies = np.array([[-4., -2., -1., 1., 4.]])
        runner.fine.return_value = (Path(), np.zeros((1, 3)), energies, [{4: 0., 5: .85}])
        with patch.object(Path, "symlink_to"), patch.object(Path, "write_text"), patch.object(bse, "_run_tool") as tool:
            bse.BseRerun.absorption(runner, lines, Path(), True, 7, attempt)
            self.assertAlmostEqual(attempt["eqp.dat"]["max_error_ev"], 0)
            energies[0, 4] += 0.5
            with self.assertRaisesRegex(gates.Fail, "independent scissor replay"):
                bse.BseRerun.absorption(runner, lines, Path(), True, 7, attempt)
            self.assertEqual(tool.call_count, 1)

    def test_interpolation_producer(self):
        counts = ("number_cond_bands_coarse 3\nnumber_val_bands_coarse 3\n"
                  "number_cond_bands_fine 2\nnumber_val_bands_fine 2\n")
        decks = {"absorption.inp": counts + "eqp_corrections", "nested/shared": counts}
        self.assertTrue(gates._inteqp_bands(decks, (2, 2), optical=True))
        self.assertFalse(gates._inteqp_bands(decks, (3, 2)))
        del decks["nested/shared"]
        self.assertFalse(gates._inteqp_bands(decks, (2, 2), optical=True))
        decks["absorption_prev.inp"] = counts + "eqp_co_corrections"
        self.assertTrue(gates._inteqp_bands(decks, (2, 2), optical=True))
        self.assertFalse(gates._inteqp_bands(decks))

    def test_degeneracy_and_periodic_mapping(self):
        points = np.array(list(itertools.product([0, 0.5], repeat=3)))
        corrections = [{5: 0.2 + point[0], 6: 0.1} for point in points]
        reference = {tuple(point - 1): {(1, 5): (3, 3.1), (1, 6): (3, 3.2 + point[0])} for point in points}
        self.assertAlmostEqual(bse.compare_corrections(points, corrections, reference, range(5, 7)), 0)
        with self.assertRaisesRegex(gates.Fail, "QP shift"):
            bse.compare_corrections(points, corrections[::-1], reference, range(5, 7))

    def test_spectra_and_direction(self):
        rows = np.array([[0, 0, 3, 0], [1, 2, 2, 1], [2, 1, 1, 2]], float)
        bse.compare_spectrum(rows, rows * [1, 1.001, 1, 1], "test")
        for col in range(4):
            wrong = rows.copy()
            wrong[:, col] *= 1.2
            with self.assertRaises(gates.Fail):
                bse.compare_spectrum(wrong, rows, "test")
        with self.assertRaises(gates.Fail):
            bse.compare_spectrum(rows[:, :2], rows, "test")
        delivered = {f"absorption_{kind}.dat": rows for kind in ("eh", "noeh")}
        states = (np.array([3., 4.]), np.array([1., 1.]))

        def replay(directory, name):
            matched = name in ("absorption_b1_eh.dat", "absorption_b2_noeh.dat")
            return b"0 0 3 0\n1 2 2 1\n2 1 1 2" if matched else b"0 0 3 0\n1 4 2 1\n2 2 1 2"

        with patch.object(Path, "read_bytes", return_value=b"3 1\n4 1"), patch.object(bse, "read_required", replay):
            for direction in (1, 2):
                result = bse.compare_direction(Path(), Path(f"eigenvalues_b{direction}.dat"), False, states, delivered)
                self.assertIn("problem", result)

    def test_missing_stage_and_shared_converter(self):
        qe = ("&control\ncalculation='bands'\n/\n&system\nibrav=2, celldm(1)=10.26, ecutwfc=25\n/\n"
              "ATOMIC_SPECIES\nK_POINTS automatic\n2 2 2 0 0 0")
        converter = "&input_pw2bgw\nwfng_flag=.true.\n/"
        decks = {"qe/input": qe, "conversion": converter, "scf": qe.replace("bands", "scf")}
        self.assertTrue(gates.scf_settings(decks))
        for stage in ("Sigma coarse grid", "eqp.dat"):
            self.assertEqual(gates.wavefunction_inputs(decks, stage, 2)["pw2bgw"], "conversion")
        with self.assertRaisesRegex(gates.Fail, "SCF"):
            gates.scf_settings({"qe/input": qe})
        with self.assertRaisesRegex(gates.Fail, "pw2bgw"):
            gates.wavefunction_inputs({"qe/input": qe}, "Sigma coarse grid", 2)
        with self.assertRaisesRegex(gates.Fail, "inteqp"):
            gates.qp_interpolation_gate([{"kpoints": {(0, 0, 0): {(1, 5): (0, 0)}}}], [], decks, Path(), {})

    def test_quality_resolution(self):
        scores = dict.fromkeys(bse.WEIGHTS, 1.0)
        self.assertEqual(bse._finish(scores, {}, band=True, exciton=False)[0], 0.4)
        self.assertEqual(bse._finish(scores, {}, band=False, exciton=True)[0], 0.6)
        report = {}
        scores["spectrum_shape"] = bse._spectral_similarity([(0, 1), (1, 1.3)], [(0, 1), (1, 1)],
                                                            low=0, high=1, report=report)
        reward, report = bse._finish(scores, report, band=True, exciton=True)
        self.assertEqual(round(reward, 2), 1.0)
        self.assertLess(report["spectrum_cosine"], 1)
        self.assertLess(report["weighted_score"], 1)


@unittest.skipUnless((CALIBRATION / "extra_test_decks" / OUTPUT).is_dir(), "saved calibration states not mounted")
class SavedStates(unittest.TestCase):
    def test_external_vs_internal(self):
        external = CALIBRATION / "fine_grid_eqp_corrections" / OUTPUT
        internal = CALIBRATION / "extra_test_decks" / OUTPUT
        words = gates.bgw_keywords((external / "inputs/bgw/absorption.inp").read_text())
        for name, bands in bse.optical_bands(words).items():
            blocks = bse.parse_eqp(bse.read_required(external, name), name)
            reference = bse.parse_eqp(bse.read_required(internal, name), name)
            points = np.array(list(blocks))
            shifts = [{band: block[1, band][1] - block[1, band][0] for band in bands} for block in blocks.values()]
            self.assertLess(bse.compare_corrections(points, shifts, reference, bands), 0.002)
            if 5 in bands:
                low = min(shifts, key=lambda row: row[5])
                high = max(shifts, key=lambda row: row[5])
                low[5], high[5] = high[5], low[5]
                with self.assertRaisesRegex(gates.Fail, "QP shift"):
                    bse.compare_corrections(points, shifts, reference, bands)

    def test_external_replay_source(self):
        output = CALIBRATION / "fine_grid_eqp_corrections" / OUTPUT
        decks = gates.inputs_gate(output / "inputs")
        blocks = bse.parse_eqp(bse.read_required(output, "eqp.dat"), "eqp.dat")
        used = range(5, 8)
        shifts = [{band: block[1, band][1] - block[1, band][0] for band in used} for block in blocks.values()]
        fine = (output, np.array(list(blocks)), None, shifts)
        runner = Mock(decks=decks)
        runner.coarse.return_value = (output, None, None)
        runner._dir.return_value = CALIBRATION / "extra_test_decks" / OUTPUT
        runner.eqp_co.return_value = "independent coarse corrections"
        with patch.object(Path, "symlink_to"), patch.object(Path, "write_text") as write, patch.object(bse, "_run_tool") as tool:
            result = bse.BseRerun.external_interpolation(runner, fine, used, True)
            self.assertEqual(tool.call_args.args[1], "inteqp")
            write.assert_any_call("independent coarse corrections")
            self.assertLess(result["max_error_ev"], 0.002)
            shifts[0][5] += 0.2
            with self.assertRaisesRegex(gates.Fail, "independent interpolation"):
                bse.BseRerun.external_interpolation(runner, fine, used, True)
            runner.decks = {name: text for name, text in decks.items() if not gates.is_inteqp_deck(name, text)}
            with self.assertRaisesRegex(gates.Fail, "no compatible interpolation input"):
                bse.BseRerun.external_interpolation(runner, fine, used, True)

    def test_saved_scissors(self):
        for case in ("scissor_with_scissors2eqp", "sigma_gamma_only_scissor", "literature_scissor_with_own_sigma",
                     "own_gamma_scissor"):
            output = CALIBRATION / case / OUTPUT
            words = gates.bgw_keywords((output / "inputs/bgw/absorption.inp").read_text())
            fine = bse._fine_qp(output, tuple(bse.optical_bands(words)))
            sigma = {"kpoints": bse.parse_eqp(bse.read_required(output, "eqp1.dat"), "eqp1.dat")}
            if case in ("scissor_with_scissors2eqp", "sigma_gamma_only_scissor"):
                self.assertEqual(bse.optical_corrections(fine, words, sigma, {}), "declared scissor")
            else:
                with self.assertRaises(gates.Fail):
                    bse.optical_corrections(fine, words, sigma, {})

    def test_raw_spectra(self):
        for name in ("absorption_eh.dat", "absorption_noeh.dat"):
            reference = table(CALIBRATION / "extra_test_decks" / OUTPUT, name)
            for case in ("fine_grid_eqp_corrections", "rounded_lattice_a543"):
                bse.compare_spectrum(table(CALIBRATION / case / OUTPUT, name), reference, name)
            for case in ("broadening_gauss_035", "broadening_voigt"):
                other = table(CALIBRATION / case / OUTPUT, name)
                bse.compare_spectrum(other, other, name)
                with self.assertRaises(gates.Fail):
                    bse.compare_spectrum(other, reference, name)

    def test_pair_routing(self):
        output = CALIBRATION / "extra_test_decks" / OUTPUT
        decks = gates.inputs_gate(output / "inputs")
        baseline = dict(decks)
        decks["bgw/absorption.inp"] = decks["bgw/absorption.inp"].replace("diagonalization", "")
        decks["trial/absorption.inp"] = decks["bgw/absorption.inp"] + "\nkernel_scaling 1.5"
        decks["trial/kernel.inp"] = decks["bgw/kernel.inp"] + "\nkernel_scaling 1.5"
        decks["trial/absorption2.inp"] = decks["bgw/absorption.inp"] + "\nvoigt_broadening"
        tables = {name: table(output, name) for name in bse.NUMERIC_FILES}
        sig = {"kpoints": bse.parse_eqp(bse.read_required(output, "eqp1.dat"), "eqp1.dat")}
        with patch.object(bse, "fine_grid_lda_gate"), patch.object(bse, "BseRerun") as runner:
            runner.return_value.absorption.return_value = output
            before = {}
            expected = bse.bse_rerun_gate(output, baseline, sig, {}, tables, Path(), [], before)
            report = {}
            actual = bse.bse_rerun_gate(output, decks, sig, {}, tables, Path(), [], report)
            for states, reference in zip(actual, expected):
                np.testing.assert_array_equal(states, reference)
            self.assertEqual(report["reproduction"], before["reproduction"])
            self.assertEqual(report["bse_rerun"]["attempts"][-1]["absorption_inp"], "bgw/absorption.inp")
            self.assertNotIn("noeh_reproduction", report["reproduction"])
            self.assertEqual(runner.return_value.absorption.call_count, 2)
            tables["absorption_noeh.dat"] = table(CALIBRATION / "broadening_voigt" / OUTPUT, "absorption_noeh.dat")
            with self.assertRaises(gates.Fail):
                bse.bse_rerun_gate(output, decks, sig, {}, tables, Path(), [], {})


if __name__ == "__main__":
    unittest.main()
