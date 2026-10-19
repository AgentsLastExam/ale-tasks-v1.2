"""Check the original three-tier scoring gates through the ALE verifier."""

import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / "verify"))
spec = importlib.util.spec_from_file_location("exact_diag_verify", TASK / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    output = tmp_path / "output"
    shutil.copytree(TASK / "oracle/assets", output)
    monkeypatch.setattr(verify, "OUTPUT", output)
    monkeypatch.setattr(verify, "REFERENCE", TASK / "verify/assets/reference_outputs")
    monkeypatch.setattr(
        verify, "METADATA", TASK / "verify/assets/metadata/verification_targets.json"
    )
    monkeypatch.setenv("ALE_VERIFICATION_PATH", str(tmp_path / "verification.json"))
    monkeypatch.setenv("ALE_VERDICT_PATH", str(tmp_path / "rewards.json"))
    return tmp_path, output


def score(tmp_path):
    verify.main()
    return json.loads((tmp_path / "rewards.json").read_text())["rewards"]["overall"]


def test_reference_solution_passes(sandbox):
    tmp_path, _ = sandbox
    assert score(tmp_path) == 1.0


def test_missing_output_scores_zero(sandbox):
    tmp_path, output = sandbox
    (output / "ground_state.npz").unlink()
    assert score(tmp_path) == 0.0


def test_invalid_third_tier_scores_two_thirds(sandbox):
    tmp_path, output = sandbox
    (output / "dynamical_sf.npz").write_bytes(b"invalid npz")
    assert score(tmp_path) == 2.0 / 3.0


def test_inconsistent_first_tier_scores_zero(sandbox):
    tmp_path, output = sandbox
    summary = json.loads((output / "results.json").read_text())
    summary["tier1"]["E0"] += 100
    (output / "results.json").write_text(json.dumps(summary))
    assert score(tmp_path) == 0.0
