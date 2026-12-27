"""Small offline regressions; no model, Zarr store or hidden target is needed."""

import itertools
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

import score_climate as grade


class PreprocessingTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(grade, "MONTHS", 24))
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.tensors = self.root / "tensors"
        self.tensors.mkdir()
        self.meta = {"train_ssps": list(grade.TRAIN_SSPS), "normalization": {}}
        self.arrays = {}
        rng = np.random.default_rng(42)
        for split, count in (("train", 72), ("test", 120)):
            for group, variables in (("input", grade.INPUT_VARS), ("output", grade.VARIABLES)):
                if group == "output" and split == "test":
                    continue
                channels = []
                for var in variables:
                    cells = 1 if var in ("CO2", "CH4") else 6
                    raw = rng.normal(2, 1, (count, cells))
                    if split == "test":
                        raw = raw[np.arange(count) % 12] + 0.001 * np.arange(count)[:, None]
                    if var in ("SO2", "BC"):
                        raw *= 1e-12
                        raw[:, 0] = 0
                    np.save(self.tensors / f"{split}_{var}.npy", raw)
                    channels.append(np.broadcast_to(raw, (count, 6)))
                data = np.stack(channels, axis=1)
                self.arrays[f"processed/{split}_{group}s.npy"] = data
                if split == "train":
                    self.meta["normalization"][group + "_mean"] = data.mean((0, 2)).tolist()
                    self.meta["normalization"][group + "_std"] = data.std((0, 2)).tolist()
        self.train = self.arrays["processed/train_inputs.npy"]
        self.targets = self.arrays["processed/train_outputs.npy"]
        self.window = self.arrays["processed/test_inputs.npy"]
        self.enterContext(patch.object(grade, "_alignments", lambda train, test, *_: [("native", train, test)]))

    def check(self, error=None):
        passed, report = grade.check_tensors(self.arrays, self.tensors, grade.archive_spec(self.meta))
        self.assertEqual(passed, error is None, report)
        if error:
            self.assertIn(error, "; ".join(report["failures"]))

    def test_all_paired_orders(self):
        for perm in itertools.permutations(range(3)):
            self.meta["train_ssps"] = [grade.TRAIN_SSPS[index] for index in perm]
            for layout in ("scenario_major", "month_major"):
                self.meta["train_layout"] = layout
                for name, data in (("inputs", self.train), ("outputs", self.targets)):
                    blocks = [np.split(data, 3)[index] for index in perm]
                    paired = np.stack(blocks, axis=int(layout == "month_major"))
                    self.arrays[f"processed/train_{name}.npy"] = paired.reshape(data.shape)
                self.check()
        self.arrays["processed/train_outputs.npy"] = self.targets
        self.check("train_outputs pr")

    def test_mixed_encodings(self):
        self.meta["storage"] = dict.fromkeys(grade.ARCHIVES, "raw")
        for name, raw in (("train_inputs", self.train), ("test_inputs", self.window)):
            for mode in grade.MODES[1:]:
                self.meta["storage"][name] = mode
                axes = (0,) if mode.startswith("cell_") else (0, 2)
                if mode.endswith("zscore"):
                    offset = self.train.mean(axes, keepdims=True)
                    scale = self.train.std(axes, keepdims=True)
                else:
                    offset = self.train.min(axes, keepdims=True)
                    scale = self.train.max(axes, keepdims=True) - offset
                encoded = (raw - offset) / np.where(scale == 0, 1, scale)
                self.arrays[f"processed/{name}.npy"] = encoded.astype(np.float16)
                self.check()
            self.meta["storage"][name] = "raw"
            self.check(name + " CO2")
            self.arrays[f"processed/{name}.npy"] = raw

    def test_repetition_and_broadcast(self):
        for index, var in enumerate(grade.INPUT_VARS):
            repeated = self.window.copy()
            repeated[:, index] = self.window[np.arange(120) % 12, index]
            self.arrays["processed/test_inputs.npy"] = repeated
            self.check("test_inputs " + var)
        self.arrays["processed/test_inputs.npy"] = self.window
        self.window[-1, 0, -1] = self.window[-2, 0, -1]
        self.check("test_inputs CO2")

    def test_joint_fit_with_correct_and_incorrect_metadata(self):
        joint = np.concatenate([self.train, self.window])
        mean, std = joint.mean((0, 2)), joint.std((0, 2))
        self.meta["storage"] = dict(train_inputs="zscore", train_outputs="raw", test_inputs="zscore")
        for split, data in (("train", self.train), ("test", self.window)):
            self.arrays[f"processed/{split}_inputs.npy"] = (data - mean[:, None]) / std[:, None]
        self.check("train_inputs CO2")
        self.meta["normalization"].update(input_mean=mean.tolist(), input_std=std.tolist())
        self.check("metadata normalization for CO2")

    def test_seasonal_model_must_restore_export_units(self):
        rain = self.targets[:, 1]
        cycle = rain.reshape(6, 12, 6).mean(axis=0)[np.arange(72) % 12]
        rain -= cycle
        self.check("train_outputs pr")
        rain += cycle
        self.check()

    def test_invalid_and_stale_metadata(self):
        for key, value in (("train_ssps", []), ("train_layout", "shuffle"), ("normalization", {}),
                           ("storage", {}), ("target_member_id", 1), ("shapes", {"train_inputs": [1]})):
            with self.assertRaises(ValueError):
                grade.archive_spec(dict(self.meta, **{key: value}))
        self.meta["normalization"]["input_std"][1] *= 1.01
        self.check("metadata normalization for SO2")

    def test_scoring_and_diagnostics(self):
        truth = np.zeros((120, 2, 6))
        truth[:, 1] = (np.arange(120) % 2)[:, None]
        preds = truth.copy()
        self.arrays["processed/test_predictions.npy"] = preds
        for rel in grade.REQUIRED:
            path = self.root / rel
            path.parent.mkdir(exist_ok=True)
            path.touch()
        for rel, data in self.arrays.items():
            np.save(self.root / rel, data)
        self.enterContext(patch.object(grade, "SHAPES", {key: data.shape for key, data in self.arrays.items()}))
        self.enterContext(patch.object(grade, "reference", return_value=dict(truth=truth, y=[], x=[], e_clim=1, e_floor=0.35)))
        self.enterContext(patch.object(grade, "check_csv", return_value=(True, "ok")))
        metadata = self.root / "processed/metadata.json"
        for invalid in ("{", "{}", "null"):
            metadata.write_text(invalid)
            self.assertEqual(grade.score(self.root, self.root)[0], 0)
        metadata.write_text(json.dumps(self.meta))
        reward, report = grade.score(self.root, self.root)
        self.assertEqual(reward, 1)
        self.assertGreater(report["diagnostics"]["unclipped_tas_skill"], 1)
        self.assertEqual(report["diagnostics"]["pr_seasonal_cycle_rmse_mm_day"], 0)
        preds[:, 1] = 0.5
        preds[0, 1, 0] = -0.01
        np.save(self.root / "processed/test_predictions.npy", preds)
        reward, report = grade.score(self.root, self.root)
        self.assertEqual(reward, 1)
        self.assertGreater(report["diagnostics"]["pr_seasonal_cycle_rmse_mm_day"], 0.49)
        self.assertEqual(report["diagnostics"]["pr_below_minus_1e-5_mm_day"], 1)
        with patch.object(grade, "check_csv", return_value=(False, "wrong order")):
            self.assertEqual(grade.score(self.root, self.root)[0], 0.95)
        (self.root / "submissions/kaggle_submission.csv").unlink()
        self.assertEqual(grade.score(self.root, self.root)[0], 0)

    def test_linear_aerosol_alignment(self):
        latitude = np.linspace(-90 + 90 / 95, 90 - 90 / 95, 48)
        longitude = 1.25 + 5 * np.arange(72)
        grid = {"y": np.linspace(-88.59, 88.59, 48), "x": longitude + 0.625}
        field = latitude[:, None] + longitude
        reference = grid["y"][:, None] + grid["x"]
        candidates = grade._linear_aerosols(field.reshape(1, -1), grid)
        wrapped = next(candidates).reshape(field.shape)
        np.testing.assert_allclose(wrapped[:, :-1], reference[:, :-1])
        np.testing.assert_allclose(wrapped[:, -1], reference[:, -1] - 360 / 8)
        np.testing.assert_allclose(next(candidates).reshape(field.shape), reference)


if __name__ == "__main__":
    unittest.main()
