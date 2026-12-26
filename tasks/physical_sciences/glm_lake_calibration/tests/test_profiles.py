"""Offline verifier regressions with small classic NetCDF files and simulated GLM exits."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
from scipy.io import netcdf_file

import glm_scoring as gs
import verify


def write_profiles(path, hours, *, width=3, count=2, count_type="i", delta=0, height=24, extra=True):
    with netcdf_file(path, "w") as dataset:
        for name, size in (("time", len(hours)), ("z", width), ("lat", 1), ("lon", 1)):
            dataset.createDimension(name, size)
        time = dataset.createVariable("time", "d", ("time",))
        time.units = f"hours since {verify.START}"
        time[:] = hours
        dataset.createVariable("NS", count_type, ("time",))[:] = count
        if extra:
            dataset.createVariable("wind", "d", ("time",))[:] = 1
        dims = ("time", "z", "lat", "lon")
        heights = dataset.createVariable("z", "d", dims)
        temps = dataset.createVariable("temp", "d", dims)
        heights[:] = 24
        temps[:] = 10
        heights[0, 0, 0, 0] = height
        temps[0, 0, 0, 0] += delta
        if width > 2:
            temps[:, 2:, 0, 0] = np.nan


class ProfileChecks(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.namelist = self.root / "glm3.nml"
        self.delivery = self.root / "output.nc"
        self.fit = self.root / "fit.nc"
        self.expected = self.root / "expected.nc"
        self.obs = pd.DataFrame({"datetime": [verify.START + pd.Timedelta(days=1)] * 20,
                                 "depth": 1, "temp_obs": 10.0})

    def score(self, *, cadence=24, dt=3600, stop="2015-12-30 12:00:00", hours=None,
              capacity=3, exit_code=0, delivery_code=0, **changes):
        self.namelist.write_bytes(
            b"&mixing\n deep_mixing = 0\n/\n" +
            f"&time\n dt = {dt}\n stop = '{stop}'\n/\n&output\n nsave = {cadence}\n/\n".encode()
        )
        end = pd.Timestamp(stop)
        steps = int((end - verify.START).total_seconds() / dt)
        fit_times = np.arange(24, steps + 1, 24) * dt / 3600
        save_times = np.arange(cadence, steps + 1, cadence) * dt / 3600
        write_profiles(self.fit, fit_times, width=capacity)
        write_profiles(self.expected, save_times, width=capacity)
        changes.setdefault("width", capacity)
        write_profiles(self.delivery, save_times if hours is None else hours, **changes)
        log = f"Running day {int(end.normalize().to_julian_date() + 0.5)}, Model Run Complete"

        def run(data, **kwargs):
            fit_run = kwargs["scratch"].name == "fit"
            self.assertIn(f"nsave = {24 if fit_run else cadence}\n".encode(), data)
            self.assertIn(f"dt = {dt}\n".encode(), data)
            self.assertIn(b"deep_mixing = 0\n", data)
            self.assertIn(b"out_dir = 'output'", data)
            if fit_run:
                return gs.Rerun(exit_code, 1.0, log, self.fit)
            return gs.Rerun(delivery_code, 1.0, log, self.expected)

        with (tempfile.TemporaryDirectory(dir=self.root) as scratch,
              patch.multiple(verify, NAMELIST=self.namelist, DELIVERED_NC=self.delivery),
              patch.object(gs, "run_glm", side_effect=run) as replay,
              patch.object(gs, "observations", return_value=self.obs)):
            result = verify.score(Path(scratch))
            if result["reward"]:
                self.assertEqual(replay.call_count, 1 if cadence == 24 else 2)
                self.assertEqual(result["common_times"], len(save_times))
            return result

    def test_legitimate_schedules(self):
        for settings in ({}, {"cadence": 1}, {"cadence": 6}, {"cadence": 744},
                         {"cadence": 30648}, {"cadence": 40001}, {"capacity": 2},
                         {"dt": 1800, "cadence": 119}, {"stop": "2015-12-29 00:00:00"}):
            with self.subTest(settings=settings):
                result = self.score(**settings)
                self.assertEqual(result["reward"], 1, result)

    def test_time_extracts(self):
        daily = np.arange(1, 2555) * 24
        for hours in (np.array([20, 104, 122, 2496]) * 24, np.delete(daily, 100),
                      daily[1:], daily[:-1], daily[1::2], daily[::-1], np.repeat(daily, 2)):
            with self.subTest(length=len(hours)):
                result = self.score(hours=hours)
                self.assertTrue(result["rmse_below_threshold"])
                self.assertEqual(result["reward"], 0)
                self.assertIn("time", result["error"])

    def test_incomplete_or_changed_profiles(self):
        for changes in ({"width": 1}, {"width": 2}, {"extra": False}, {"count": 1},
                        {"count": 0}, {"count": 2.5, "count_type": "d"}, {"height": np.nan},
                        {"delta": np.inf}, {"cadence": 6, "delta": 0.02}, {"height": 24.02}):
            with self.subTest(changes=changes):
                result = self.score(**changes)
                self.assertTrue(result["rmse_below_threshold"])
                self.assertFalse(result["delivered_matches_rerun"])
                self.assertEqual(result["reward"], 0)
        self.assertEqual(self.score(delta=0.009, height=24.009)["reward"], 1)

    def test_fit_and_clean_exit_gates(self):
        self.obs["temp_obs"] = 11.5
        result = self.score()
        self.assertEqual(result["rmse_margin_c"], 0)
        self.assertEqual(result["reward"], 0)
        self.obs["temp_obs"] = 11.499
        self.obs.loc[0, "depth"] = 5
        result = self.score()
        self.assertEqual(result["coverage_fraction"], 0.95)
        self.assertEqual(result["reward"], 1)
        self.obs.loc[1, "depth"] = 5
        result = self.score()
        self.assertGreater(result["rmse_margin_c"], 0)
        self.assertEqual(result["reward"], 0)
        self.obs["depth"] = 1
        result = self.score(exit_code=-11)
        self.assertTrue(result["rerun_output_present"])
        self.assertEqual(result["rerun_exit_code"], -11)
        self.assertEqual(result["reward"], 0)
        result = self.score(cadence=6, delivery_code=-11)
        self.assertTrue(result["rmse_below_threshold"])
        self.assertTrue(result["delivery_rerun_output_present"])
        self.assertEqual(result["delivery_rerun_exit_code"], -11)
        self.assertEqual(result["reward"], 0)


if __name__ == "__main__":
    unittest.main()
