"""Check the preserved v1.1 American option score gates through ALE."""

import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / "verify"))
spec = importlib.util.spec_from_file_location("american_option_verify", TASK / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    output = tmp_path / "output"
    reference = tmp_path / "reference"
    shutil.copytree(TASK / "oracle/assets", output)
    shutil.copytree(TASK / "verify/assets", reference)
    monkeypatch.setattr(verify, "OUTPUT", output)
    monkeypatch.setattr(verify, "REFERENCE", reference)
    monkeypatch.setenv("ALE_VERIFICATION_PATH", str(tmp_path / "verification.json"))
    monkeypatch.setenv("ALE_VERDICT_PATH", str(tmp_path / "rewards.json"))
    return tmp_path, output, reference


def score(root):
    verify.main()
    return json.loads((root / "rewards.json").read_text())["rewards"]["overall"]


def test_reference_outputs_score_one(sandbox):
    root, _, _ = sandbox
    assert score(root) == 1.0


def test_empty_output_scores_zero(sandbox):
    root, output, _ = sandbox
    shutil.rmtree(output)
    output.mkdir()
    assert score(root) == 0.0


def test_corrupted_boundary_scores_zero(sandbox):
    root, output, _ = sandbox
    (output / "exercise_boundary_tier2.npy").write_bytes(b"not numpy")
    assert score(root) == 0.0


def test_missing_reference_scores_zero(sandbox):
    root, _, reference = sandbox
    (reference / "results.json").unlink()
    assert score(root) == 0.0
