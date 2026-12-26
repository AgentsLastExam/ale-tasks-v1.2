"""Isolate reporting and diagnostic gates; synthetic histories are not physical solutions."""

import json
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

import cartesian_check
import mee_dynamics as model
import score_outputs as scorer
import tier3_contract as contract
import verify


class Tier2Reporting(unittest.TestCase):
    def setUp(self):
        self.section = dict(
            method="RK4 velocity-aligned spiral", n_revolutions=1321,
            transfer_time_s=17208543, transfer_time_days=199.17,
            dv_total_m_s=4651.167281, edelbaum_dv_m_s=4651.173195,
            dv_ratio_to_edelbaum=0.999999,
        )

    def check(self, **changes):
        return scorer._check_tier2_reporting({"tier2": self.section | changes})

    def test_rounded_reports(self):
        self.assertEqual(self.check(), [])
        self.assertEqual(self.check(method="tangential_thrust_spiral", n_revolutions=1322,
                                    dv_ratio_to_edelbaum=1.0), [])

    def test_field_errors_individually(self):
        inverse = self.section["edelbaum_dv_m_s"] / self.section["dv_total_m_s"]
        for field, value in (
            ("method", " \t"), ("method", 7), ("n_revolutions", True),
            ("n_revolutions", 1321.0), ("n_revolutions", 1321.14),
            ("transfer_time_days", 200), ("dv_ratio_to_edelbaum", inverse),
            ("edelbaum_dv_m_s", 0),
        ):
            with self.subTest(field=field, value=value):
                self.assertIn(field, " ".join(self.check(**{field: value})))
        for field in ("transfer_time_days", "dv_ratio_to_edelbaum"):
            section = self.section.copy()
            del section[field]
            with self.assertRaisesRegex(ValueError, field):
                scorer._check_tier2_reporting({"tier2": section})
            with self.assertRaisesRegex(ValueError, field):
                self.check(**{field: float("nan")})


class Tier3Diagnostics(unittest.TestCase):
    def setUp(self):
        self.rows = np.zeros((7201, 15))
        self.rows[:, 0] = np.linspace(0, model.TF, len(self.rows))
        self.rows[:, 1:8] = model.INITIAL
        self.rows[:, 6] = np.arange(len(self.rows)) * 0.1
        self.rows[:, -1] = -1
        self.rows[-1, 1:6] = model.TARGET * model.SCALE[:5]
        self.control = np.zeros((len(self.rows), 4))
        self.control[:, 0] = self.rows[:, 0]
        self.section = dict(
            method="collocation", formulation=contract.VERSION, shooting_converged=True,
            final_sma_km=42164, final_eccentricity=0, final_inclination_deg=0,
            transfer_time_days=300, final_mass_kg=model.M0, fuel_consumed_kg=0,
            dv_total_m_s=0, initial_costates=self.rows[0, 8:].tolist(),
            constraint_violation_norm=0, hamiltonian_initial=0, hamiltonian_final=0,
        )
        self.metrics = dict(
            constraint_norm=0, hamiltonian_initial=0, hamiltonian_final=0,
            hamiltonian_range_normalized=0, hamiltonian_scale_normalized=0,
            hamiltonian_gap_integral=0, hamiltonian_gap_max=0,
        )
        self.defects = np.zeros(14)
        self.replay = dict(success=True, rhs_evaluations=10, terminal_orbit_norm=0,
                           position_discrepancy=1e-3, velocity_discrepancy=2e-4,
                           mass_discrepancy_normalized=1e-6)
        self.diagnostics = {}

    def check(self):
        record = {"tier3": self.section}
        with (
            patch.object(contract, "optimality_metrics", return_value=self.metrics),
            patch.object(contract, "integrated_defects", return_value=(self.defects, np.zeros(14))),
            patch.object(cartesian_check, "replay", return_value=self.replay) as replay,
        ):
            failures = contract.check(record, record, self.rows, self.control, self.diagnostics)
            self.assertEqual(replay.called, self.diagnostics["replay"]["status"] != "not_run")
            json.dumps(self.diagnostics, allow_nan=False)
            return failures

    def test_methods(self):
        self.assertEqual(self.check(), [])
        self.section["method"] = "multiple shooting"
        self.assertEqual(self.check(), [])
        del self.section["method"]
        self.assertIn("tier3.method", self.check()[0])
        self.section["method"] = "  "
        self.assertIn("tier3.method", self.check()[0])
        self.assertEqual(self.diagnostics["replay"]["status"], "not_run")

    def test_sampling(self):
        self.control[7, 1] = 0.06
        self.assertEqual(self.check(), ["tier3 adjacent control change exceeds 0.05"])
        self.assertEqual(self.diagnostics["control_change_violations"], 2)
        self.assertEqual(self.diagnostics["first_control_change_violation"],
                         {"rows_zero_based": [6, 7], "change_norm": 0.06})
        self.assertNotIn("summed_defects", self.diagnostics)
        self.control[7, 1] = 0.05
        self.control[1, 0] = self.rows[1, 0] = 3601
        self.assertEqual(self.check(), ["tier3 time gap exceeds 3600 s"])
        self.assertNotIn("first_control_change_violation", self.diagnostics)

    def test_history_failure(self):
        self.metrics["hamiltonian_range_normalized"] = 0.0018
        self.defects[0] = 0.00159
        self.assertEqual(len(self.check()), 2)
        self.assertEqual(self.diagnostics["summed_defects"][0], self.defects[0])
        self.assertEqual(self.diagnostics["hamiltonian_range_limit"], 1e-4)
        self.assertEqual(self.diagnostics["replay"]["status"], "not_run")

    def test_replay_gate(self):
        self.assertEqual(self.check(), [])
        self.assertEqual(self.diagnostics["replay"]["status"], "passed")
        self.replay["position_discrepancy"] = 0.001156
        self.assertTrue(self.check())
        self.assertEqual(self.diagnostics["replay"]["position_discrepancy"], 0.001156)
        self.assertEqual(self.diagnostics["replay"]["status"], "failed")
        self.replay["velocity_discrepancy"] = float("nan")
        self.assertTrue(self.check())
        self.replay = dict(success=False, message="surface")
        self.assertIn("surface", self.check()[0])


class ReplayProtocol(unittest.TestCase):
    def test_knot_stops_are_not_comparison_rows(self):
        times = np.arange(2003, dtype=float)
        rows = np.zeros((len(times), 15))
        rows[:, 0] = times
        rows[:, 1:8] = model.INITIAL
        control = np.zeros((len(times), 4))
        control[:, 0] = times
        control[:, 1] = times / len(times)
        indices = np.linspace(0, len(times) - 1, 2001, dtype=int)
        skipped = np.setdiff1d(np.arange(len(times)), indices)
        position, velocity = model.cartesian(model.INITIAL)
        scaled = np.r_[position / model.RE, velocity / np.sqrt(model.MU / model.RE), 1.0]
        stops = []

        def advance(time):
            left = len(stops)
            self.assertEqual(time, times[left + 1])
            factory.call_args.args[0](time, scaled)
            _, _, pair, controls, _ = rates.call_args.args
            self.assertTrue(np.array_equal(pair, times[left:left + 2]))
            self.assertTrue(np.array_equal(controls, control[left:left + 2, 1:]))
            stops.append(time)
            if time in skipped:
                return 2 * scaled
            if time == indices[10]:
                return scaled * np.array([1.002] * 3 + [1.003] * 3 + [0.9998])
            return scaled

        with (
            patch.object(cartesian_check, "ode") as factory,
            patch.object(cartesian_check, "inertial_rates", return_value=np.zeros(7)) as rates,
        ):
            driver = factory.return_value
            driver.set_integrator.return_value = driver
            driver.integrate.side_effect = advance
            driver.successful.return_value = True
            measured = cartesian_check.replay(rows, control)
            factory.assert_called_once()
            driver.set_initial_value.assert_called_once()
            driver.set_integrator.assert_called_once_with(
                "dop853", rtol=3e-11, atol=3e-11, first_step=300, max_step=300, nsteps=10000
            )
        self.assertTrue(measured["success"])
        self.assertEqual(len(stops), 2002)
        self.assertAlmostEqual(measured["position_discrepancy"], 0.002 / 1.002)
        self.assertAlmostEqual(measured["velocity_discrepancy"], 0.003 / 1.003)
        self.assertAlmostEqual(measured["mass_discrepancy_normalized"], 0.0002)


class ImplementationEvidence(unittest.TestCase):
    def test_inventory_does_not_certify_source(self):
        directory = Path(__file__).parent
        self.assertEqual(verify.implementation_evidence(directory / "absent"),
                         {"status": "missing", "nonempty_files": 0})
        with patch.object(Path, "rglob", return_value=[]):
            self.assertEqual(verify.implementation_evidence(directory)["status"], "missing")
        for file in (directory / "implementation_audit.md", directory / "cartesian_check.py"):
            with patch.object(Path, "rglob", return_value=[file]):
                self.assertEqual(verify.implementation_evidence(directory),
                                 {"status": "needs_inspection", "nonempty_files": 1})


if __name__ == "__main__":
    unittest.main()
