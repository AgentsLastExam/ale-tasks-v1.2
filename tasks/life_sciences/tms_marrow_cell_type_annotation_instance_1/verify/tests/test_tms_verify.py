"""Check original TMS output, reference, and classification gates."""

import csv
import importlib.util
import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest


VERIFY_DIR = Path(__file__).resolve().parents[1]
scorer_spec = importlib.util.spec_from_file_location("tms_score", VERIFY_DIR / "eval.py")
scorer = importlib.util.module_from_spec(scorer_spec)
scorer_spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("tms_verify", VERIFY_DIR / "verify.py")
verify = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {"eval": scorer}):
    spec.loader.exec_module(verify)


@pytest.fixture
def files(tmp_path, monkeypatch):
    output = tmp_path / "predictions.csv"
    reference = tmp_path / "ground_truth.csv"
    monkeypatch.setattr(verify, "OUTPUT", output)
    monkeypatch.setattr(verify, "REFERENCE", reference)
    monkeypatch.setenv("ALE_VERIFICATION_PATH", str(tmp_path / "verification.json"))
    monkeypatch.setenv("ALE_VERDICT_PATH", str(tmp_path / "rewards.json"))
    return output, reference, tmp_path / "rewards.json"


def write_csv(path, header, labels):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["cell_id", header])
        writer.writerows((f"cell_{i}", label) for i, label in enumerate(labels))


def score(files):
    verify.main()
    return json.loads(files[2].read_text())["rewards"]["overall"]


def test_missing_output_precedes_missing_reference(files):
    assert score(files) == 0.0


def test_missing_reference_with_output_is_an_evaluator_error(files):
    files[0].touch()
    with pytest.raises(RuntimeError, match="evaluator-controlled reference missing"):
        verify.main()


@pytest.mark.parametrize("invalid", ["prediction", "reference"])
def test_invalid_csv_raises_like_original(files, invalid):
    output, reference, _ = files
    labels = verify.CANONICAL_ALLOWED_LABELS
    write_csv(reference, "cell_type", labels)
    write_csv(output, "predicted_cell_type", labels)
    (output if invalid == "prediction" else reference).write_text("bad header\n")
    with pytest.raises(ValueError):
        verify.main()


@pytest.mark.parametrize(
    "prediction, expected", [("correct", 1.0), ("wrong", 0.0), ("unsupported", 0.0)]
)
def test_classification_score(files, prediction, expected):
    output, reference, _ = files
    labels = verify.CANONICAL_ALLOWED_LABELS
    write_csv(reference, "cell_type", labels)
    if prediction == "correct":
        predicted = labels
    elif prediction == "wrong":
        predicted = labels[1:] + labels[:1]
    else:
        predicted = ["unknown label"] * len(labels)
    write_csv(output, "predicted_cell_type", predicted)
    assert score(files) == expected
