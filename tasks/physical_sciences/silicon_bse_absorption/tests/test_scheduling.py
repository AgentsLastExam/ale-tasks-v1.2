"""Offline scheduling and scoring controls; all scientific executables are mocked."""

import contextlib
import importlib.util
import io
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import tomllib
from types import ModuleType
import unittest
from unittest.mock import Mock, patch

import numpy as np

import replay_runtime as runtime
import score_silicon_bse as bse
import silicon_gates as gates


class SchedulingTests(unittest.TestCase):
    def test_stage_reservations_and_fresh_calls(self):
        now = [10000.0]
        report = {}
        with patch.object(runtime.time, "monotonic", side_effect=lambda: now[0]):
            budget = runtime.ReplayBudget(report, {"band": 10, "sigma": 20, "optical": 30})
            with budget.stage("band"):
                now[0] += 3
                self.assertEqual(runtime.time_left(), 7)
            with self.assertRaises(runtime.ReplayLimit), budget.stage("sigma"):
                now[0] += 25
                self.assertEqual(runtime.time_left(), 0)
            with budget.stage("optical"):
                self.assertEqual(runtime.time_left(), 30)
                now[0] += 2
            with budget.stage("band"):
                self.assertEqual(runtime.time_left(), 7)
            fresh = runtime.ReplayBudget({}, {"band": 10})
            with fresh.stage("band"):
                self.assertEqual(runtime.time_left(), 10)
        self.assertIsNone(runtime.ACTIVE_DEADLINE.get())
        self.assertEqual(report["replay_budget"]["sigma"]["remaining_seconds"], 0)

    def test_expiration_does_not_launch_and_timeout_reaps_mpi(self):
        process = Mock(pid=12345)
        process.wait.side_effect = [subprocess.TimeoutExpired(["kernel.cplx.x"], 4), 0]
        with patch.object(runtime.subprocess, "Popen", return_value=process) as launch, \
                patch.object(runtime.os, "killpg") as kill, patch.object(runtime, "time_left", return_value=4):
            with self.assertRaises(subprocess.TimeoutExpired):
                runtime.execute(["mpirun", "kernel.cplx.x"], Path(), None, {}, 100)
            self.assertTrue(launch.call_args.kwargs["start_new_session"])
            self.assertEqual(process.wait.call_args_list[0].kwargs["timeout"], 4)
            kill.assert_called_once_with(12345, signal.SIGKILL)
            self.assertEqual(process.wait.call_count, 2)
        with patch.object(runtime.subprocess, "Popen") as launch, patch.object(runtime, "time_left", return_value=0):
            with self.assertRaises(runtime.VerifierFault):
                runtime.execute(["kernel.cplx.x"], Path(), None, {}, 100)
            launch.assert_not_called()

    def test_sigma_slack_can_be_spent_only_once(self):
        now = [0.]
        report = {}
        with patch.object(runtime.time, "monotonic", side_effect=lambda: now[0]):
            budget = runtime.ReplayBudget(report)
            with budget.stage("sigma"):
                now[0] += 60
            with budget.stage("optical"):
                self.assertEqual(runtime.time_left(), 21 * 60)
                now[0] += 30
            with budget.stage("optical"):
                self.assertEqual(runtime.time_left(), 21 * 60 - 30)
            with self.assertRaises(runtime.ReplayLimit), budget.stage("sigma"):
                self.fail("a transferred allowance cannot be reused")

    def test_declared_budget_exhaustion_loses_only_dependent_points(self):
        for failure, expected in (("band", .6), ("optical", .4)):
            with self.subTest(failure=failure):
                band, optical, report = self.parts(**{failure + "_error": runtime.ReplayLimit("budget")})
                score, report = bse._finish(dict.fromkeys(bse.WEIGHTS, 1), report,
                                            band=band, exciton=optical)
                self.assertEqual(score, expected)
                self.assertEqual(report["verification_status"], "complete")
                self.assertIn("budget", str(report["failures"]))

    def test_band_sampling_keeps_edges_and_is_independent_of_row_order(self):
        points = [(4, (i / 100., 0., 0.), 0.) for i in range(100)]
        keep = {(0.03, 0., 0.), (0.97, 0., 0.)}
        def solve(keys, nbnd, *args):
            return np.zeros((len(keys), nbnd))
        with patch.object(gates, "verifier_lda", side_effect=solve) as run:
            for rows in (points, points[::-1]):
                gates._lda_deviations(rows, keep, Path(), "vbm", "test", limit=12)
        a, b = [call.args[0] for call in run.call_args_list]
        np.testing.assert_array_equal(a, b)
        self.assertLessEqual(len(a), 12 + len(keep))
        self.assertTrue(keep.issubset(set(map(tuple, a))))

    def test_fine_sampling_keeps_both_optical_grids_extrema(self):
        fine = {}
        for name, offset in (("eqp.dat", 0.), ("eqp_q.dat", 0.01)):
            for band in (4, 5):
                for x in (.1, .2, .3):
                    fine[name, (x + offset, 0., 0.), 1, band] = (x, x)
        with (patch.object(gates, "crystal_map", return_value=np.eye(3)),
             patch.object(gates, "VERIFIER_BASIS", np.eye(3)), patch.object(gates, "_tight_lda") as run):
            gates.fine_grid_lda_gate(fine, {}, Path(), {})
        self.assertEqual(run.call_args.args[1], {(x, 0., 0.) for x in (.1, .11, .3, .31)})
        self.assertEqual(run.call_args.args[-2], gates.MAX_FINE_KPOINTS)

    def test_dense_grid_coverage_and_boundary(self):
        gamma = (0., 0., 0.)
        targets = dict(enumerate([gamma, (.5, 0., .5), (.25, .25, .25), (.5, .5, .5)]))
        self.assertEqual(len(gates._recompute_points(targets, 5)), 4)
        selected = gates._recompute_points(targets, 6)
        self.assertEqual(selected[0], gamma)
        self.assertEqual(len(selected), 2)
        self.assertEqual(selected, gates._recompute_points(dict(reversed(list(targets.items()))), 6))

    def test_dense_path_still_requires_a_valid_production_pair(self):
        coarse = ["number_val_bands_coarse 4", "number_cond_bands_coarse 5"]
        kernel = ["number_val_bands 4", "number_cond_bands 5"]
        checks = {"bse_states": {"mode": "tda"}}
        self.assertTrue(bse.dense_consistency(6, coarse, kernel, checks))
        self.assertFalse(bse.dense_consistency(5, coarse, kernel, checks))
        for mode in ("partial", "full_bse"):
            self.assertFalse(bse.dense_consistency(6, coarse, kernel, {"bse_states": {"mode": mode}}))
        for flag in ("full_bse", "voigt_broadening"):
            self.assertFalse(bse.dense_consistency(8, coarse + [flag], kernel, checks))
        with self.assertRaises(gates.Fail):
            bse.dense_consistency(6, coarse, kernel[:1] + ["number_cond_bands 4"], checks)

    def test_resource_fault_is_not_input_rejection(self):
        for code, diagnostic in ((137, "killed"), (1, "cannot allocate memory"),
                                 (1, "unexpected internal failure"), (-9, "degeneracy override")):
            with self.subTest(code=code, diagnostic=diagnostic), self.assertRaises(runtime.VerifierFault):
                runtime.tool_failure("kernel", code, diagnostic)
        with self.assertRaises(runtime.InputRejected):
            runtime.tool_failure("absorption", 1, "ERROR: degeneracy check; use degeneracy_check_override")
        with patch.object(runtime.subprocess, "Popen", side_effect=FileNotFoundError("missing executable")):
            with self.assertRaises(runtime.VerifierFault):
                runtime.execute(["kernel.cplx.x"], Path(), None, {}, 100)

    def test_kernel_cache_invariance_and_changed_meaning(self):
        lines = ["number_val_bands 4", "number_cond_bands 4", "bare_coulomb_cutoff 25"]
        equivalent = ["bare_coulomb_cutoff 2.5d1", "number_cond_bands 4.0", "number_val_bands 4"]
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[2]) as temporary:
            root = Path(temporary)
            runner = object.__new__(bse.BseRerun)
            runner.cache = {}
            runner.static_epsilon = Mock(return_value=(root / "epsilon", "epsilon.inp"))
            runner.coarse = Mock(return_value=(root / "coarse", None, None))
            sequence = []

            def directory(stem):
                destination = root / f"{stem}{len(sequence)}"
                destination.mkdir()
                sequence.append(destination)
                return destination

            runner._dir = directory
            with patch.object(bse, "_run_tool") as execute:
                original = runner.kernel("one/kernel.inp", lines, False, 10)
                self.assertEqual(original, runner.kernel("renamed/kernel.inp", equivalent, False, 10))
                self.assertEqual(execute.call_count, 1)
                for changed in (["number_val_bands 4", "number_cond_bands 5", "bare_coulomb_cutoff 25"],
                                ["number_val_bands 4", "number_cond_bands 4", "bare_coulomb_cutoff 25.01"]):
                    self.assertNotEqual(original, runner.kernel("one/kernel.inp", changed, False, 10))
                runner.static_epsilon.return_value = (root / "different_epsilon", "other.inp")
                self.assertNotEqual(original, runner.kernel("one/kernel.inp", lines, False, 10))
                self.assertEqual(execute.call_count, 4)
                runner.kernel("one/kernel.inp", lines, True, 10)
                self.assertEqual(execute.call_count, 5)
                execute.side_effect = runtime.VerifierFault("unfinished kernel")
                with self.assertRaises(runtime.VerifierFault):
                    runner.kernel("one/kernel.inp", lines, False, 12)
                execute.side_effect = None
                runner.kernel("one/kernel.inp", lines, False, 12)
                self.assertEqual(execute.call_count, 7)

    def test_symmetry_order_and_default(self):
        self.assertFalse(bse.coarse_symmetry(""))
        self.assertFalse(bse.coarse_symmetry("no_symmetries_coarse_grid"))
        self.assertTrue(bse.coarse_symmetry("use_symmetries_coarse_grid"))
        self.assertFalse(bse.coarse_symmetry("use_symmetries_coarse_grid\nno_symmetries_coarse_grid"))
        self.assertTrue(bse.coarse_symmetry("no_symmetries_coarse_grid\nuse_symmetries_coarse_grid"))
        self.assertNotEqual(bse.kernel_settings_key(["fermi_level_absolute", "fermi_level_relative"]),
                            bse.kernel_settings_key(["fermi_level_relative", "fermi_level_absolute"]))

    def parts(self, band_error=None, optical_error=None):
        report = {"failures": [], "chain": {}, "band_gate": {}, "bse_gate": {}}
        states = ((np.array([3.2, 4]), np.ones(2)), (np.array([3.3, 4.1]), np.ones(2)))
        with patch.object(bse, "sigma_gamma", side_effect=lambda valid, *args: valid), \
                patch.object(bse, "sigma_grid_gate", side_effect=lambda valid, *args: valid), \
                patch.object(bse, "qp_interpolation_gate", side_effect=band_error), \
                patch.object(bse, "bse_rerun_gate", return_value=states, side_effect=optical_error) as optical:
            band, exciton, *_ = bse._parts(Path(), Path(), {}, [{"file": "eqp1.dat"}], [], {},
                                          [(25, "card")], (25, "card"), None, {}, {}, report)
            optical.assert_called_once()
        return band, exciton, report

    def test_timeouts_localize_but_do_not_award_unverified_credit(self):
        values = dict.fromkeys(bse.WEIGHTS, 1.0)
        for part in ("band", "exciton"):
            error = subprocess.TimeoutExpired(["pw.x"], 7) if part == "band" else runtime.VerifierFault("kernel timeout")
            band, optical, report = self.parts(error if part == "band" else None, error if part == "exciton" else None)
            with self.assertRaises(runtime.VerificationIncomplete) as caught:
                bse._finish(values, report, band=band, exciton=optical)
            result = caught.exception.report
            self.assertEqual(result["parts_status"][part], "unverified")
            self.assertIsNone(result["parts_passed"][part])
            self.assertNotIn("weighted_score", result)
            self.assertAlmostEqual(result["verified_subtotal"], 0.6 if part == "band" else 0.4)

    def test_invalid_work_retains_only_independent_credit(self):
        values = dict.fromkeys(bse.WEIGHTS, 1.0)
        for band_error, optical_error, expected in ((None, None, 1), (gates.Fail("wrong QP"), None, .6),
                                                     (None, gates.Fail("wrong excitons"), .4)):
            band, optical, report = self.parts(band_error, optical_error)
            reward, report = bse._finish(values, report, band=band, exciton=optical)
            self.assertAlmostEqual(reward, expected)
            self.assertEqual(report["verification_status"], "complete")

    def test_state_permutation_and_near_miss(self):
        reference = (np.array([3.0, 3.2, 3.4]), np.array([.1, 1, 1]))
        permutation = (reference[0][::-1], reference[1][::-1])
        self.assertNotIn("problem", bse.rerun_comparison(permutation, reference))
        for shift, acceptable in ((.009, True), (.011, False), (.12, False)):
            changed = (reference[0].copy(), reference[1].copy())
            changed[0][0] += shift
            checked = bse.rerun_comparison(changed, reference)
            self.assertEqual("problem" not in checked, acceptable)
            reward, _ = bse._finish(dict.fromkeys(bse.WEIGHTS, 1), {}, band=True, exciton="problem" not in checked)
            self.assertAlmostEqual(reward, 1 if acceptable else .4)

    def test_failed_scf_comparison_is_unverified_unless_another_matches(self):
        matched = {"ecutwfc_ry": 25, "scf_grid": "card", "scf_card": "card", "max_abs_deviation_ev": .001,
                   "worst_band": 4, "worst_k_bohr": [0, 0, 0]}
        settings = [(25, gates.VERIFIER_SCF_CARD), (30, gates.VERIFIER_SCF_CARD)]
        with patch.object(gates, "_lda_deviations", side_effect=[runtime.VerifierFault("OOM"), matched]):
            self.assertEqual(gates._tight_lda([], set(), Path(), "vbm", "table", settings, .03, 10, {}), settings[1])
        with patch.object(gates, "_lda_deviations", side_effect=[runtime.VerifierFault("OOM"),
                                                               {**matched, "max_abs_deviation_ev": .2}]):
            with self.assertRaises(runtime.VerifierFault):
                gates._tight_lda([], set(), Path(), "vbm", "table", settings, .03, 10, {})
        with patch.object(gates, "_lda_deviations", return_value={**matched, "max_abs_deviation_ev": .2}):
            with self.assertRaises(gates.Fail):
                gates._tight_lda([], set(), Path(), "vbm", "table", settings, .03, 10, {})

    def test_entrypoint_writes_no_reward_for_incomplete_verification(self):
        fake_orbit = ModuleType("orbit_verify")
        fake_orbit.write = Mock()
        specification = importlib.util.spec_from_file_location("silicon_verify_test", Path(__file__).with_name("verify.py"))
        module = importlib.util.module_from_spec(specification)
        with patch.dict(sys.modules, {"orbit_verify": fake_orbit}):
            specification.loader.exec_module(module)
        error = runtime.VerificationIncomplete({"parts_status": {"band": "passed", "exciton": "unverified"}})
        with patch.object(module, "score", side_effect=error), contextlib.redirect_stderr(io.StringIO()) as diagnostic:
            self.assertEqual(module.main(), 1)
        fake_orbit.write.assert_not_called()
        self.assertIn("unverified", diagnostic.getvalue())
        with patch.object(module, "score", return_value=(.4, {})):
            self.assertEqual(module.main(), 0)
        fake_orbit.write.assert_called_once_with({"reward": .4, "report": {}})

    def test_declared_resource_envelope(self):
        configuration = tomllib.loads((Path(__file__).resolve().parents[1] / "task.toml").read_text())
        self.assertEqual(configuration["agent"]["timeout_sec"], 18000)
        self.assertEqual(configuration["environment"]["cpus"], 4)
        self.assertEqual(configuration["verifier"]["environment"]["cpus"], runtime.VERIFIER_RANKS)
        self.assertEqual(configuration["verifier"]["timeout_sec"], sum(runtime.STAGE_SECONDS.values()) + 120)
        self.assertEqual(configuration["verifier"]["environment"]["memory_mb"], 15360)

    def test_empty_delivery_and_broken_replay_are_different(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[2]) as temporary:
            directory = Path(temporary)
            for unused in range(2):
                reward, report = bse.score(directory, directory)
                self.assertEqual(reward, 0)
                self.assertEqual(report["verification_status"], "complete")
            with self.assertRaises(runtime.VerifierFault):
                bse.replay_eqp(directory, "eqp.dat")
            (directory / "eqp.dat").write_text("0 0 0 1\n1 4 0 .3\n")
            self.assertEqual(bse.replay_eqp(directory, "eqp.dat")[(0, 0, 0)][1, 4], (0, .3))
            (directory / "eqp.dat").write_text("0 0 0 1\n")
            with self.assertRaises(runtime.VerifierFault):
                bse.replay_eqp(directory, "eqp.dat")

    def test_sigma_timeout_then_production_and_numerical_mismatch(self):
        gamma = (0., 0., 0.)
        block = {band: {"SX-X": .1, "CH": .2, "Emf": 0., "Eqp0": .3, "Eqp1": .3} for band in (4, 5)}
        sig = {"file": "eqp1.dat", "report": {}, "kpoints": {gamma: {(1, 4): (0., .3), (1, 5): (3., 3.3)}},
               "blocks": {gamma: block}}
        entries = [{"qgrid": 2, "sigma_inp": f"sigma{number}.inp", "epsilon_inp": "epsilon.inp",
                    "sigma": [], "epsilon": []} for number in (1, 2)]
        completed = [(gamma, 1, block)]
        wrong = [(gamma, 1, {band: {**values, "CH": .4} for band, values in block.items()})]
        temporary_directory = tempfile.TemporaryDirectory
        for results, expected in (([subprocess.TimeoutExpired(["sigma.cplx.x"], 5), completed], "pass"),
                                  ([runtime.VerifierFault("OOM"), wrong], "unverified"),
                                  ([[], wrong], "unverified"),
                                  ([[(gamma, 1, {4: block[4]})], wrong], "unverified"),
                                  ([wrong, wrong], "invalid")):
            with self.subTest(expected=expected), contextlib.ExitStack() as stack:
                run = Mock(grid=[gamma])
                run.sigma.side_effect = results
                stack.enter_context(patch.object(gates, "crystal_map", return_value=np.eye(3)))
                stack.enter_context(patch.object(gates, "SigmaRecompute", return_value=run))
                stack.enter_context(patch.object(gates, "recompute_settings", return_value=entries))
                stack.enter_context(patch.object(gates, "wfn_shifts", return_value=[gamma]))
                stack.enter_context(patch.object(gates, "_with_band_defaults", side_effect=lambda entry, *args: entry))
                stack.enter_context(patch.object(gates, "_production_order", return_value=0))
                stack.enter_context(patch.object(gates, "screening_inputs", return_value={}))
                stack.enter_context(patch.object(gates.tempfile, "TemporaryDirectory", side_effect=lambda **kwargs:
                    temporary_directory(dir=Path(__file__).resolve().parents[2], **kwargs)))
                report = {}
                arguments = ([sig], {}, Path(), report, (25, gates.VERIFIER_SCF_CARD))
                if expected == "pass":
                    self.assertEqual(gates.sigma_recompute_gate(*arguments), [sig])
                    self.assertEqual(report["unverified_eqp"], [])
                else:
                    with self.assertRaises(runtime.VerifierFault if expected == "unverified" else gates.Fail):
                        gates.sigma_recompute_gate(*arguments)
                self.assertEqual(run.sigma.call_count, 2)

    def test_optical_timeout_can_recover_but_is_not_a_mismatch(self):
        decks = {"kernel.inp": "number_val_bands 4\nnumber_cond_bands 4",
                 "absorption1.inp": "number_val_bands_coarse 4\nnumber_cond_bands_coarse 4",
                 "absorption2.inp": "number_val_bands_coarse 4\nnumber_cond_bands_coarse 4\nenergy_resolution .2"}
        tables = {"eigenvalues.dat": [[3.2, 1]], "eigenvalues_noeh.dat": [[3.3, 1]]}
        states = ((np.array([3.2]), np.ones(1)), (np.array([3.3]), np.ones(1)))
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[2]) as temporary:
            output = Path(temporary)
            (output / "eigenvalues.dat").touch()
            with patch.object(bse, "bse_gate", return_value=states), patch.object(bse, "BseRerun") as factory, \
                    patch.object(bse, "compare_direction", return_value={}) as compare:
                runner = factory.return_value
                runner.absorption.return_value = output
                runner.kernel.side_effect = [subprocess.TimeoutExpired(["kernel.cplx.x"], 5), output]
                report = {}
                self.assertIs(bse.bse_rerun_gate(output, decks, {}, {}, tables, Path(), [], report), states)
                self.assertIn("verification_error", report["bse_rerun"]["attempts"][0])
                self.assertNotIn("problem", report["bse_rerun"]["attempts"][0])
                self.assertIn("kernel_seconds", report["bse_rerun"]["attempts"][0])
                compare.assert_called_once()
                runner.kernel.side_effect = subprocess.TimeoutExpired(["kernel.cplx.x"], 5)
                with self.assertRaises(runtime.VerifierFault):
                    bse.bse_rerun_gate(output, decks, {}, {}, tables, Path(), [], {})
                runner.kernel.side_effect = None
                runner.kernel.return_value = output
                compare.return_value = {"problem": "states differ by 0.12 eV"}
                with self.assertRaises(gates.Fail):
                    bse.bse_rerun_gate(output, decks, {}, {}, tables, Path(), [], {})


if __name__ == "__main__":
    unittest.main()
