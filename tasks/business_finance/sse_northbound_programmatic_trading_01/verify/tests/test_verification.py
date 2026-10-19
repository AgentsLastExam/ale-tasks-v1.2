"""Exercise the original scorer's gates and preserve infrastructure failures."""

import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / "verify"))
spec = importlib.util.spec_from_file_location("sse_verify", TASK / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    output = tmp_path / "research_answers.json"
    shutil.copy2(TASK / "oracle/assets/research_answers.json", output)
    reference = tmp_path / "reference"
    shutil.copytree(TASK / "verify/assets", reference)
    manifest = tmp_path / "document_manifest.json"
    shutil.copy2(TASK / "image/assets/input/document_manifest.json", manifest)
    monkeypatch.setattr(verify, "OUTPUT", output)
    monkeypatch.setattr(verify, "REFERENCE", reference)
    monkeypatch.setattr(verify, "MANIFEST", manifest)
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


def test_wrong_conclusion_only_loses_that_question(sandbox):
    root, output, _ = sandbox
    data = json.loads(output.read_text())
    question = next(iter(data.values()))
    question["conclusion"] = "Unknown" if question["conclusion"] != "Unknown" else "Yes"
    output.write_text(json.dumps(data))
    assert score(root) == pytest.approx(2 / 3)


def test_missing_question_is_hard_gate(sandbox):
    root, output, _ = sandbox
    data = json.loads(output.read_text())
    data.pop(next(iter(data)))
    output.write_text(json.dumps(data))
    assert score(root) == 0.0


def test_invalid_json_and_missing_reference_raise_like_original(sandbox):
    root, output, reference = sandbox
    output.write_text("{")
    with pytest.raises(json.JSONDecodeError):
        score(root)
    output.write_text("{}")
    (reference / "answer_key.json").unlink()
    with pytest.raises(RuntimeError, match="missing evaluator inputs"):
        score(root)
