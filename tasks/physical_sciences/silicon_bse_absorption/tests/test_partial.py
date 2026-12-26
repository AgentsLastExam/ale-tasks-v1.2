"""Check evidence boundaries with real files. Substitute only the expensive replay steps."""

from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import numpy as np

import score_silicon_bse as bse
from test_replay import CALIBRATION, OUTPUT


class PartialTests(TestCase):
    def test_plots_are_local_and_cannot_earn_standalone_credit(self):
        full = dict.fromkeys(bse.WEIGHTS, 1)
        for plot, loss in (("absorption.png", .03), ("bandstructure_inteqp.png", .02)):
            report = {"plot_dimensions": {k: [640, 480] for k in bse.PNG_FILES if k != plot}}
            score, _ = bse._finish(full, report, band=True, exciton=True)
            self.assertAlmostEqual(score, 1 - loss)
            self.assertAlmostEqual(report["plot_deductions"][plot], loss)
            self.assertEqual(bse._finish(full, report, band=False, exciton=False)[0], 0)

    def run_case(self, case, missing=None):
        output = CALIBRATION / case / OUTPUT
        read = bse.read_required

        def present(folder, name, *args):
            if name == missing:
                raise bse.Fail(f"missing {name}")
            return read(folder, name, *args)

        states = ((np.array([3.4, 4.2]), np.ones(2)), (np.array([3.5, 4.3]), np.ones(2)))
        with (patch.object(bse, "read_required", side_effect=present),
              patch.object(bse, "dft_gate", return_value=(25, "card")),
              patch.object(bse, "sigma_recompute_gate", side_effect=lambda valid, *a, **k: valid),
              patch.object(bse, "qp_interpolation_gate"),
              patch.object(bse, "bse_rerun_gate", return_value=states) as optical):
            score, report = bse.score(output, Path(__file__).parent / "assets")
            self.assertEqual(optical.called, report["parts_passed"]["exciton"])
        return score, report

    def test_missing_one_table_preserves_the_other_branch(self):
        for name in bse.NUMERIC_FILES:
            with self.subTest(name=name):
                score, report = self.run_case("blank_png", name)
                self.assertGreater(score, 0)
                is_band = name == "bandstructure.dat"
                self.assertEqual(report["parts_passed"], {"band": not is_band, "exciton": is_band})
                self.assertEqual(set(report["invalid_tables"]), {"band" if is_band else "exciton"})

    def test_invalid_plot_is_charged_to_verified_science_only(self):
        for name in ("blank_png", "png_signature_only"):
            score, report = self.run_case(name)
            self.assertGreater(score, .4)
            self.assertGreater(report["plot_deductions"]["absorption.png"], 0)
            self.assertEqual(report["plot_deductions"]["bandstructure_inteqp.png"], 0)
