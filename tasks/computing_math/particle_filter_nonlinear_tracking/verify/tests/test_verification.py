"""Regression cases for the preserved v1.1 score gates and ALE verifier."""

import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / "verify"))
spec = importlib.util.spec_from_file_location("particle_verify", TASK / "verify/verify.py")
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


def score(tmp_path):
    verify.main()
    verdict = json.loads((tmp_path / "rewards.json").read_text())
    return verdict["rewards"]["overall"]


def test_reference_solution_passes(sandbox):
    tmp_path, _, _ = sandbox
    assert score(tmp_path) == 1.0


def test_empty_output_scores_zero(sandbox):
    tmp_path, output, _ = sandbox
    shutil.rmtree(output)
    output.mkdir()
    assert score(tmp_path) == 0.0


def test_missing_optional_third_tier_scores_half(sandbox):
    tmp_path, output, _ = sandbox
    (output / "tier3_results.npz").unlink()
    summary = json.loads((output / "results.json").read_text())
    del summary["tier3"]
    (output / "results.json").write_text(json.dumps(summary))
    assert score(tmp_path) == 0.5


def test_inconsistent_summary_scores_zero(sandbox):
    tmp_path, output, _ = sandbox
    summary = json.loads((output / "results.json").read_text())
    summary["tier2"]["overall_rmse_pos"] = 0
    (output / "results.json").write_text(json.dumps(summary))
    assert score(tmp_path) == 0.0


def test_malformed_optional_npz_scores_zero(sandbox):
    tmp_path, output, _ = sandbox
    (output / "tier3_results.npz").write_bytes(b"invalid npz")
    assert score(tmp_path) == 0.0


def test_missing_reference_scores_zero(sandbox):
    tmp_path, _, reference = sandbox
    (reference / "tier2_results.npz").unlink()
    assert score(tmp_path) == 0.0
