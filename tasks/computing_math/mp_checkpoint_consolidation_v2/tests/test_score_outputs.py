"""Small offline regressions for checkpoint precision and JSON-safe grading."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import torch
from safetensors.torch import save_file

import score_outputs


class CheckpointScoringTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory()))
        self.weight = torch.tensor([[0.0, 0.2]], dtype=torch.float32)
        save_file({"weight": self.weight}, self.directory / "expected_model.safetensors")
        (self.directory / "expected_keys.json").write_text('["weight"]')
        metadata = {"tensor_tolerance": 1e-6, "logit_tolerance": 1e-3, "expected_missing_after_load": []}
        (self.directory / "variant_metadata.json").write_text(json.dumps(metadata))

    def score(self, weight, scale=1.0):
        save_file({"weight": weight}, self.directory / "model.safetensors")
        inputs = torch.tensor([[scale, 0.0]])
        reference_logits = inputs @ self.weight.T
        model = torch.nn.Linear(2, 1, bias=False)
        with (
            patch.object(score_outputs, "_load_reference_model", return_value=model),
            patch.object(torch, "load", side_effect=[inputs, reference_logits]),
        ):
            report = score_outputs.score_submission(
                submission_dir=self.directory,
                reference_dir=self.directory,
                reference_model_dir=self.directory,
            )
        json.dumps(report, allow_nan=False)
        return report

    def test_original_and_losslessly_widened(self):
        for weight in (self.weight, self.weight.double()):
            with self.subTest(dtype=weight.dtype):
                report = self.score(weight)
                self.assertEqual(report["score"], 1)
                self.assertEqual(report["max_tensor_abs_diff"], 0)

    def test_parameter_boundary(self):
        for error, expected in ((1e-6, 1), (1.01e-6, 0)):
            with self.subTest(error=error):
                weight = self.weight.double()
                weight[0, 0] = error
                report = self.score(weight)
                self.assertEqual(report["max_tensor_abs_diff"], error)
                self.assertTrue(report["passes_logit_tolerance"])
                self.assertEqual(report["score"], expected)

    def test_logit_gate_is_independent(self):
        weight = self.weight.clone()
        weight[0, 0] = 5e-7
        for scale, expected in ((1900.0, 1), (2100.0, 0)):
            with self.subTest(scale=scale):
                report = self.score(weight, scale)
                self.assertTrue(report["passes_tensor_tolerance"])
                self.assertEqual(report["score"], expected)

    def test_wrong_order(self):
        report = self.score(self.weight.flip([1]))
        self.assertTrue(report["matches_expected_load_result"])
        self.assertFalse(report["passes_tensor_tolerance"])
        self.assertEqual(report["score"], 0)

    def test_nonfinite_parameter(self):
        for value in (float("nan"), float("inf"), -float("inf")):
            with self.subTest(value=value):
                weight = self.weight.clone()
                weight[0, 0] = value
                report = self.score(weight)
                self.assertEqual(report["score"], 0)
                self.assertFalse(report["passes_tensor_tolerance"])
                self.assertIn("parameter weight", report["error"])

    def test_nonfinite_logits_from_finite_parameters(self):
        weight = self.weight.clone()
        weight[0, 0] = 3e38
        report = self.score(weight, 2.0)
        self.assertEqual(report["score"], 0)
        self.assertFalse(report["passes_logit_tolerance"])
        self.assertIn("logits", report["error"])

    def test_nonfinite_reference_is_not_a_submission_error(self):
        with self.assertRaisesRegex(ValueError, "verifier reference"):
            score_outputs._absolute_errors(self.weight, torch.full_like(self.weight, float("nan")))
