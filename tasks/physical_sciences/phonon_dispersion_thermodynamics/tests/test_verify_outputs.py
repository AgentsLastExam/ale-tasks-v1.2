"""Data-only regression tests. Run beside verify.py with the private reference staged."""

import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest

import numpy as np

from verify_outputs import REQUIRED_FILES, evaluate_output_tree


class OutputTests(unittest.TestCase):
    def setUp(self):
        source = Path(os.environ.get("PHONON_TEST_REFERENCE", Path(__file__).parent / "assets/reference"))
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.reference = root / "reference"
        self.output = root / "output"
        for folder in (self.reference, self.output):
            folder.mkdir()
            for name in REQUIRED_FILES:
                shutil.copyfile(source / name, folder / name)

    def change_array(self, name, key, transform):
        with np.load(self.reference / name, allow_pickle=False) as archive:
            arrays = dict(archive)
        arrays[key] = transform(arrays[key])
        np.savez_compressed(self.output / name, **arrays)

    def change_summary(self, tier, key, value):
        summary = json.loads((self.reference / "results.json").read_text())
        summary[tier][key] = value
        (self.output / "results.json").write_text(json.dumps(summary))

    def check_score(self, score, reason=None):
        report = evaluate_output_tree(self.output, self.reference)
        self.assertEqual(report["score"], score, report)
        self.assertEqual(report["passed"], bool(score))
        if reason is not None:
            self.assertIn(reason, "\n".join(report["failures"]))

    def test_equivalent_formats(self):
        self.change_array("dos.npz", "dos", lambda values: values.astype(">f8"))
        self.change_summary("tier2", "acoustic_at_gamma", [0, 0.0])
        self.check_score(1)

    def test_chain_benchmark(self):
        with np.load(self.reference / "diatomic_1d.npz", allow_pickle=False) as chain:
            acoustic = chain["omega_acoustic"]
            optical = chain["omega_optical"]
            grid = np.linspace(0, np.pi, 101)
            np.testing.assert_allclose(chain["q_points"], grid, rtol=1e-10, atol=1e-12)
            self.assertTrue(np.all((0 <= acoustic) & (acoustic <= optical)))
            trace = 2 + 2 / 1.7
            determinant = 4 * np.sin(grid / 2)**2 / 1.7
            np.testing.assert_allclose(acoustic**2 + optical**2, trace, rtol=0, atol=1e-12)
            np.testing.assert_allclose((acoustic * optical)**2, determinant, rtol=0, atol=1e-12)
        self.check_score(1)

        def perturb(values):
            values[50] += 0.01
            return values

        self.change_array("diatomic_1d.npz", "omega_acoustic", perturb)
        self.check_score(0, "omega_acoustic 1/101 values differ")

    def test_float32_inside_numerical_tolerance(self):
        for name, key in (("dos.npz", "dos"), ("thermodynamics.npz", "energy")):
            with self.subTest(key=key):
                self.change_array(name, key, lambda values: values.astype("f4"))
                self.check_score(0, f"{key} must be a float64 array")
                shutil.copyfile(self.reference / name, self.output / name)

    def test_summary_types(self):
        for tier, key, value in (
            ("tier2", "negative_eigenvalue_count", False),
            ("tier2", "num_q_points", 200.0),
            ("tier3", "q_grid_size", [100, 100.0]),
            ("tier2", "acoustic_at_gamma", [0, "0"]),
            ("tier3", "dos_integral", "4.0"),
            ("tier1", "max_acoustic_at_gamma", False),
            ("tier3", "cv_low_T", float("nan")),
        ):
            with self.subTest(key=key):
                self.change_summary(tier, key, value)
                self.check_score(0, f"{tier}.{key} requires")

    def test_signed_roundoff(self):
        raw = np.array([[-1.11e-16, 2.22e-16], [-3.33e-16, 7.77e-16]])

        def clean_gamma(values):
            values[[0, -1], :2] = np.sqrt(np.where(np.abs(raw) <= 1e-10, 0, raw))
            return values

        self.change_array("dispersion_2d.npz", "frequencies", clean_gamma)
        self.change_summary("tier2", "negative_eigenvalue_count", int((raw < -1e-10).sum()))
        self.check_score(1)
        self.change_summary("tier2", "negative_eigenvalue_count", int((raw < 0).sum()))
        self.check_score(0, "negative_eigenvalue_count mismatch")

    def test_both_gamma_endpoints(self):
        for endpoint in (0, -1):
            for frequency, score in ((1e-10, 1), (5e-9, 0)):
                with self.subTest(endpoint=endpoint, frequency=frequency):
                    def perturb(values):
                        values[endpoint, 1] = frequency
                        return values

                    self.change_array("dispersion_2d.npz", "frequencies", perturb)
                    self.check_score(score, None if score else "acoustic modes at Gamma")

    def test_missing_or_broken_submission_and_reference(self):
        for name in ("dos.npz", "results.json"):
            with self.subTest(name=name):
                original = (self.reference / name).read_bytes()
                (self.output / name).unlink()
                self.check_score(0, f"missing output file: {name}")
                (self.reference / name).unlink()
                with self.assertRaisesRegex(RuntimeError, "Invalid private reference"):
                    self.check_score(0)
                (self.reference / name).write_bytes(original)
                (self.output / name).write_bytes(original[:8])
                self.check_score(0, f"invalid output {name}")
                (self.reference / name).write_bytes(original[:8])
                with self.assertRaisesRegex(RuntimeError, "Invalid private reference"):
                    self.check_score(0)
                (self.reference / name).write_bytes(original)
                (self.output / name).write_bytes(original)

    def test_invalid_schema_on_either_side(self):
        self.change_array("dos.npz", "dos", lambda values: values[:-1])
        self.check_score(0, "shape mismatch")
        with self.assertRaisesRegex(RuntimeError, "shape mismatch"):
            evaluate_output_tree(self.reference, self.output)
        self.change_array("dos.npz", "dos", lambda values: np.full_like(values, np.nan))
        self.check_score(0, "non-finite")
        with self.assertRaisesRegex(RuntimeError, "non-finite"):
            evaluate_output_tree(self.reference, self.output)
        shutil.copyfile(self.reference / "dos.npz", self.output / "dos.npz")
        self.change_summary("tier2", "extra", 1)
        self.check_score(0, "tier2 keys mismatch")
        with self.assertRaisesRegex(RuntimeError, "tier2 keys mismatch"):
            evaluate_output_tree(self.reference, self.output)

    def test_one_bad_bin(self):
        def perturb(values):
            values[100] += 1.0
            return values

        self.change_array("dos.npz", "dos", perturb)
        self.check_score(0, "dos.npz:dos 1/500 values differ")


if __name__ == "__main__":
    unittest.main()
