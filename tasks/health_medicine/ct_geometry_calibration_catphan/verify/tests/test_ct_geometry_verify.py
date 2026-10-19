"""Exercise the v1.1 geometry evaluator's output and reference gates."""

import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest


VERIFY_PATH = Path(__file__).resolve().parents[1] / "verify.py"
spec = importlib.util.spec_from_file_location("ct_geometry_verify", VERIFY_PATH)
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


@pytest.fixture
def files(tmp_path, monkeypatch):
    output = tmp_path / "output"
    output.mkdir()
    reference = tmp_path / "reference.npy"
    monkeypatch.setattr(verify, "OUTPUT", output)
    monkeypatch.setattr(verify, "REFERENCE", reference)
    monkeypatch.setenv("ALE_VERIFICATION_PATH", str(tmp_path / "verification.json"))
    monkeypatch.setenv("ALE_VERDICT_PATH", str(tmp_path / "rewards.json"))
    return output, reference, tmp_path / "rewards.json"


def score(files):
    verify.main()
    return json.loads(files[2].read_text())["rewards"]["overall"]


def test_missing_output_scores_zero_before_missing_reference(files):
    assert score(files) == 0.0


def test_missing_reference_with_outputs_is_an_evaluator_error(files):
    output, _, _ = files
    (output / "geometry_calibrated.json").touch()
    (output / "reconstructed_calibrated.npy").touch()
    with pytest.raises(RuntimeError, match="evaluator-controlled reference missing"):
        verify.main()


@pytest.mark.parametrize("empty", ["output", "reference"])
def test_empty_array_bytes_score_zero(files, empty):
    output, reference, _ = files
    (output / "geometry_calibrated.json").touch()
    image = np.linspace(0, 1, 121, dtype=np.float32).reshape(11, 11)
    np.save(reference, image)
    np.save(output / "reconstructed_calibrated.npy", image + 0.0001)
    (reference if empty == "reference" else output / "reconstructed_calibrated.npy").write_bytes(b"")
    assert score(files) == 0.0


@pytest.mark.parametrize("change, expected", [(0.0, 0.0), (0.0001, 1.0), (0.1, 0.0)])
def test_identity_and_numerical_gates(files, change, expected):
    output, reference, _ = files
    (output / "geometry_calibrated.json").touch()
    image = np.linspace(0, 1, 121, dtype=np.float32).reshape(11, 11)
    np.save(reference, image)
    np.save(output / "reconstructed_calibrated.npy", image + change)
    assert score(files) == expected
