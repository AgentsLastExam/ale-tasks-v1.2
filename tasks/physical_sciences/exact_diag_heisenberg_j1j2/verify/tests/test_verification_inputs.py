"""Check the v1.1 evaluator's required and optional inputs."""

import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / "verify"))
spec = importlib.util.spec_from_file_location("heisenberg_verify", TASK / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    output = tmp_path / "output"
    reference = tmp_path / "reference"
    output.mkdir()
    reference.mkdir()
    for directory in (output, reference):
        for name in verify.REQUIRED_OUTPUT_FILES:
            (directory / name).touch()
    monkeypatch.setattr(verify, "OUTPUT", output)
    monkeypatch.setattr(verify, "REFERENCE", reference)
    monkeypatch.setattr(verify, "METADATA", tmp_path / "metadata.json")
    monkeypatch.setenv("ALE_VERIFICATION_PATH", str(tmp_path / "verification.json"))
    monkeypatch.setenv("ALE_VERDICT_PATH", str(tmp_path / "rewards.json"))
    return tmp_path, output, reference


def score(root):
    verify.main()
    return json.loads((root / "rewards.json").read_text())["rewards"]["overall"]


def test_missing_metadata_uses_scorer_default(inputs, monkeypatch):
    root, _, _ = inputs

    def scorer(output, reference, metadata):
        assert metadata is None
        return SimpleNamespace(score=1.0, tier1_passed=True, tier2_passed=True, tier3_passed=True)

    monkeypatch.setattr(verify, "score_submission", scorer)
    assert score(root) == 1.0


def test_missing_reference_returns_zero(inputs):
    root, _, reference = inputs
    (reference / "ground_state.npz").unlink()
    assert score(root) == 0.0


def test_metadata_directory_returns_zero(inputs):
    root, _, _ = inputs
    (root / "metadata.json").mkdir()
    assert score(root) == 0.0


def test_scorer_exception_returns_zero(inputs, monkeypatch):
    root, _, _ = inputs

    def scorer(*args):
        raise ValueError("bad submission")

    monkeypatch.setattr(verify, "score_submission", scorer)
    assert score(root) == 0.0
