"""Exercise v1.1's weighted numeric tolerance and error behavior."""

import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / "verify"))
spec = importlib.util.spec_from_file_location("fee_verify", TASK / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    output = tmp_path / "output.json"
    reference = tmp_path / "reference.json"
    shutil.copy2(TASK / "oracle/assets/arbitration_fee_results.json", output)
    shutil.copy2(TASK / "verify/assets/answer_key.json", reference)
    monkeypatch.setattr(verify, "OUTPUT", output)
    monkeypatch.setattr(verify, "REFERENCE", reference)
    monkeypatch.setenv("ALE_VERIFICATION_PATH", str(tmp_path / "verification.json"))
    monkeypatch.setenv("ALE_VERDICT_PATH", str(tmp_path / "rewards.json"))
    return tmp_path, output, reference


def score(root):
    verify.main()
    return json.loads((root / "rewards.json").read_text())["rewards"]["overall"]


def test_reference_and_missing_submission(sandbox):
    root, output, _ = sandbox
    assert score(root) == 1.0
    output.unlink()
    assert score(root) == 0.0


def test_each_component_has_its_original_weight(sandbox):
    root, output, _ = sandbox
    data = json.loads(output.read_text())
    case = next(iter(data.values()))
    case["institution_fee_rmb"] = 0
    output.write_text(json.dumps(data))
    assert score(root) == pytest.approx(0.93)


def test_decimal_tolerance(sandbox):
    root, output, _ = sandbox
    data = json.loads(output.read_text())
    case = next(iter(data.values()))
    case["institution_fee_rmb"] = str(float(case["institution_fee_rmb"]) + 0.01)
    output.write_text(json.dumps(data))
    assert score(root) == 1.0
    case["institution_fee_rmb"] = str(float(case["institution_fee_rmb"]) + 0.02)
    output.write_text(json.dumps(data))
    assert score(root) == pytest.approx(0.93)


def test_invalid_output_or_reference_yields_zero(sandbox):
    root, output, reference = sandbox
    output.write_text("{")
    assert score(root) == 0.0
    output.write_text("{}")
    reference.unlink()
    assert score(root) == 0.0
