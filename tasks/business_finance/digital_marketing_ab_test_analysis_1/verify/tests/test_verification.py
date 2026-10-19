"""Check the v1.1 weighted A/B scoring contract through the ALE verifier."""

import csv
import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / "verify"))
spec = importlib.util.spec_from_file_location("ab_verify", TASK / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    shutil.copytree(TASK / "image/assets/input", tmp_path / "input")
    shutil.copytree(TASK / "oracle/assets", tmp_path / "output")
    shutil.copytree(TASK / "verify/assets", tmp_path / "reference")
    monkeypatch.setattr(verify, "TASK_ROOT", tmp_path)
    monkeypatch.setattr(verify, "REFERENCE", tmp_path / "reference")
    monkeypatch.setenv("ALE_VERIFICATION_PATH", str(tmp_path / "verification.json"))
    monkeypatch.setenv("ALE_VERDICT_PATH", str(tmp_path / "rewards.json"))
    return tmp_path


def score(tmp_path):
    verify.main()
    return json.loads((tmp_path / "rewards.json").read_text())["rewards"]["overall"]


def test_reference_outputs_score_one(sandbox):
    assert score(sandbox) == 1.0


def test_missing_outputs_score_zero(sandbox):
    shutil.rmtree(sandbox / "output")
    (sandbox / "output").mkdir()
    assert score(sandbox) == 0.0


def test_missing_report_preserves_other_components(sandbox):
    (sandbox / "output/experiment_report.md").unlink()
    assert score(sandbox) == 0.8


def test_wrong_primary_rate_loses_only_its_component(sandbox):
    path = sandbox / "output/experiment_results.tsv"
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f, delimiter="\t")
        columns = reader.fieldnames
        rows = list(reader)
    next(row for row in rows if row["metric"] == "opened_rate")["control_rate"] = "0"
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns, delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)
    assert score(sandbox) == 0.85


def test_invalid_reference_scores_zero_when_all_outputs_exist(sandbox):
    (sandbox / "reference/experiment_report.md").unlink()
    assert score(sandbox) == 0.0


def test_recommendation_paragraph_containing_both_choices_loses_report_credit(sandbox):
    path = sandbox / "output/experiment_report.md"
    text = path.read_text(encoding="utf-8")
    marker = "## Recommendation"
    prefix, section = text.split(marker, 1)
    # Keep the reference recommendation and add the opposite decision to the
    # same paragraph, as observed in the first migrated-agent trajectory.
    first, _, rest = section.lstrip("\n").partition("\n\n")
    opposite = "hold" if "ship" in first.lower() else "ship"
    path.write_text(
        prefix + marker + "\n\n" + first.rstrip() + " Otherwise " + opposite + ".\n\n" + rest
    )
    assert score(sandbox) == 0.8
