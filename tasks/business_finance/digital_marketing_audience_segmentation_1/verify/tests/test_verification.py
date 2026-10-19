"""Check v1.1's hard gates and weighted segmentation scores through ALE."""

import csv
import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / "verify"))
spec = importlib.util.spec_from_file_location("segmentation_verify", TASK / "verify/verify.py")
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


def test_reference_and_missing_output(sandbox):
    root, output, _ = sandbox
    assert score(root) == 1.0
    (output / "segment_definition.json").unlink()
    assert score(root) == 0.0


def test_private_demographic_column_is_hard_gate(sandbox):
    root, output, _ = sandbox
    path = output / "audience_roster.csv"
    with path.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        fields, rows = reader.fieldnames, list(reader)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=[*fields, "age"])
        writer.writeheader()
        writer.writerows(rows)
    assert score(root) == 0.0


def test_missing_reference_matches_legacy_zero(sandbox):
    root, _, reference = sandbox
    (reference / "overlap_report.tsv").unlink()
    assert score(root) == 0.0


def test_incorrect_stats_reduce_weighted_score(sandbox):
    root, output, _ = sandbox
    path = output / "segment_definition.json"
    data = json.loads(path.read_text())
    data["audience_stats"]["total_qualifying"] = 0
    path.write_text(json.dumps(data))
    assert 0.0 < score(root) < 1.0
