"""Check the v1.1 classification, amount, and capital gates through ALE."""

import csv
import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / "verify"))
spec = importlib.util.spec_from_file_location("basel_verify", TASK / "verify/verify.py")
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


def rewrite_rows(path, change):
    with path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        fields = reader.fieldnames
        rows = list(reader)
    change(rows)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def test_reference_and_empty_output(sandbox):
    root, output, _ = sandbox
    assert score(root) == 1.0
    shutil.rmtree(output)
    output.mkdir()
    assert score(root) == 0.0


@pytest.mark.parametrize(("wrong", "expected"), [(6, 1.0), (7, 0.0)])
def test_category_accuracy_threshold(sandbox, wrong, expected):
    root, output, _ = sandbox

    def change(rows):
        for row in rows[:wrong]:
            row["Loss_Event_Category"] = "EL2" if row["Loss_Event_Category"] == "EL1" else "EL1"

    rewrite_rows(output / "classified_events.csv", change)
    assert score(root) == expected


def test_incorrect_loss_amount_fails(sandbox):
    root, output, _ = sandbox
    rewrite_rows(output / "classified_events.csv", lambda rows: rows[0].update(Loss_Amount_CNY="0"))
    assert score(root) == 0.0


def test_missing_reference_is_verifier_failure(sandbox):
    _, _, reference = sandbox
    (reference / "gold_capital_calculation.json").unlink()
    with pytest.raises(RuntimeError, match="missing verifier assets"):
        verify.main()
