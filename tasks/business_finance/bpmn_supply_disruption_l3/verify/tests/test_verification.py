"""Check ALE's wrapper against the original BPMN scoring chain."""

import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / "verify"))
spec = importlib.util.spec_from_file_location("bpmn_verify", TASK / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    output = tmp_path / "output"
    shutil.copytree(TASK / "oracle/assets", output)
    monkeypatch.setattr(verify, "OUTPUT", output)
    monkeypatch.setenv("ALE_VERIFICATION_PATH", str(tmp_path / "verification.json"))
    monkeypatch.setenv("ALE_VERDICT_PATH", str(tmp_path / "rewards.json"))
    return tmp_path, output


def score(tmp_path):
    verify.main()
    return json.loads((tmp_path / "rewards.json").read_text())["rewards"]["overall"]


def test_reference_bundle_scores_one(sandbox):
    root, _ = sandbox
    assert score(root) == 1.0


def test_missing_required_output_scores_zero(sandbox):
    root, output = sandbox
    (output / "test_results.json").unlink()
    assert score(root) == 0.0


def test_invalid_bpmn_matches_original_zero(sandbox):
    root, output = sandbox
    (output / "modified_process.bpmn20.xml").write_text("not xml")
    assert score(root) == 0.0
