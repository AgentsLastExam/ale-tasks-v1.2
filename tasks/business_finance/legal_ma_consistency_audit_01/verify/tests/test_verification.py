"""Check v1.1's recall gate, penalties and evaluator error behavior."""

import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / "verify"))
spec = importlib.util.spec_from_file_location("ma_verify", TASK / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    output = tmp_path / "audit_report.md"
    reference = tmp_path / "gold_findings.json"
    shutil.copy2(TASK / "oracle/assets/audit_report.md", output)
    shutil.copy2(TASK / "verify/assets/gold_findings.json", reference)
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


def test_missing_finding_and_oversized_report(sandbox):
    root, output, _ = sandbox
    full = output.read_text()
    output.write_text(full.split("## Finding 1:")[0] + full.split("## Finding 2:")[1])
    assert score(root) == 0.0
    output.write_text(full + "x" * 200_001)
    assert score(root) == 0.0


def test_unsupported_finding_loses_point_two(sandbox):
    root, output, _ = sandbox
    output.write_text(output.read_text() + "\n## Finding 5: Unsupported discrepancy\nNo support.\n")
    assert score(root) == pytest.approx(0.8)


def test_wrong_page_loses_point_one(sandbox):
    root, output, _ = sandbox
    output.write_text(output.read_text().replace("Announcement, Page 1:", "Announcement, Page 99:"))
    assert score(root) == pytest.approx(0.9)


def test_invalid_reference_yields_zero(sandbox):
    root, _, reference = sandbox
    reference.write_text("{")
    assert score(root) == 0.0
    reference.unlink()
    assert score(root) == 0.0
