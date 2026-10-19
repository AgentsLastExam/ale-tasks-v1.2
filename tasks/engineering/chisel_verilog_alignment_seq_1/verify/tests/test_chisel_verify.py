"""Check the released Chisel scorer's input and source-location gates."""

import importlib.util
import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest


VERIFY_DIR = Path(__file__).resolve().parents[1]
scorer_spec = importlib.util.spec_from_file_location("chisel_score", VERIFY_DIR / "score.py")
scorer = importlib.util.module_from_spec(scorer_spec)
scorer_spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("chisel_verify", VERIFY_DIR / "verify.py")
verify = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {"score": scorer}):
    spec.loader.exec_module(verify)


@pytest.fixture
def files(tmp_path, monkeypatch):
    output, reference = tmp_path / "answer.json", tmp_path / "reference.json"
    monkeypatch.setattr(verify, "OUTPUT", output)
    monkeypatch.setattr(verify, "REFERENCE", reference)
    monkeypatch.setenv("ALE_VERIFICATION_PATH", str(tmp_path / "verification.json"))
    monkeypatch.setenv("ALE_VERDICT_PATH", str(tmp_path / "rewards.json"))
    return output, reference, tmp_path / "rewards.json"


def score(files):
    verify.main()
    return json.loads(files[2].read_text())["rewards"]["overall"]


def answer():
    return {
        "target_signal": "stateReg == 2'h2",
        "target_location_in_optimized_sv": "example",
        "chisel_sources": ["Fifo.scala:10:20"],
    }


@pytest.mark.parametrize(
    "invalid", ["missing_output", "missing_reference", "bad_output", "bad_reference"]
)
def test_missing_or_invalid_json_scores_zero(files, invalid):
    output, reference, _ = files
    output.write_text(json.dumps(answer()))
    reference.write_text(json.dumps({"chisel_sources": ["Fifo.scala:10:20"]}))
    if invalid == "missing_output":
        output.unlink()
    elif invalid == "missing_reference":
        reference.unlink()
    elif invalid == "bad_output":
        output.write_text("{")
    else:
        reference.write_text("{")
    assert score(files) == 0.0


def test_invalid_reference_structure_preserves_original_error(files):
    output, reference, _ = files
    output.write_text(json.dumps(answer()))
    reference.write_text("{}")
    with pytest.raises(KeyError):
        verify.main()


@pytest.mark.parametrize(
    "variant, expected", [("exact", 1.0), ("wrong_signal", 0.9), ("wrong_sources", 0.2)]
)
def test_scoring_gates(files, variant, expected):
    output, reference, _ = files
    actual = answer()
    if variant == "wrong_signal":
        actual["target_signal"] = "other"
    elif variant == "wrong_sources":
        actual["chisel_sources"] = ["Fifo.scala:11:20"]
    output.write_text(json.dumps(actual))
    reference.write_text(json.dumps({"chisel_sources": ["Fifo.scala:10:20"]}))
    assert score(files) == pytest.approx(expected)
