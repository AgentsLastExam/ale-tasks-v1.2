"""Exercise the preserved v1.1 CFR scoring gates through ALE."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / "verify"))
spec = importlib.util.spec_from_file_location("cfr_verify", TASK / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    output = tmp_path / "results.json"
    monkeypatch.setattr(verify, "OUTPUT", output)
    monkeypatch.setenv("ALE_VERIFICATION_PATH", str(tmp_path / "verification.json"))
    monkeypatch.setenv("ALE_VERDICT_PATH", str(tmp_path / "rewards.json"))
    return tmp_path, output


def score(tmp_path):
    verify.main()
    return json.loads((tmp_path / "rewards.json").read_text())["rewards"]["overall"]


def test_historical_solver_passes(sandbox):
    tmp_path, output = sandbox
    output.write_bytes((TASK / "oracle/assets/results.json").read_bytes())
    assert score(tmp_path) == 1.0


def test_original_reference_is_only_partial_credit(sandbox):
    tmp_path, output = sandbox
    output.write_bytes((TASK / "verify/assets/results.json").read_bytes())
    assert score(tmp_path) == 0.67


def test_missing_or_malformed_results_score_zero(sandbox):
    tmp_path, output = sandbox
    assert score(tmp_path) == 0.0
    output.write_bytes(b"\xffinvalid json")
    assert score(tmp_path) == 0.0


def test_invalid_tier1_is_a_zero_score_gate(sandbox):
    tmp_path, output = sandbox
    result = json.loads((TASK / "oracle/assets/results.json").read_text())
    result["tier1"]["game_value"] += 1
    output.write_text(json.dumps(result))
    assert score(tmp_path) == 0.0


def test_invalid_tier2_only_keeps_tier1_credit(sandbox):
    tmp_path, output = sandbox
    result = json.loads((TASK / "oracle/assets/results.json").read_text())
    result["tier2"]["average_strategy"] = {}
    output.write_text(json.dumps(result))
    assert score(tmp_path) == 0.33
