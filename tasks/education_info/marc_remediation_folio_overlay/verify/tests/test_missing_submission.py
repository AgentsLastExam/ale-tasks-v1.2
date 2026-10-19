"""Check the v1.1 evaluator's missing-path behavior."""

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

VERIFY = Path(__file__).resolve().parents[1] / "verify.py"
spec = importlib.util.spec_from_file_location("marc_verify", VERIFY)
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


@pytest.fixture
def paths(tmp_path, monkeypatch):
    submission = tmp_path / "submission"
    evaluator = tmp_path / "evaluator"
    monkeypatch.setattr(verify, "SUBMISSION", submission)
    monkeypatch.setattr(verify, "EVALUATOR", evaluator)
    monkeypatch.setenv("ALE_VERIFICATION_PATH", str(tmp_path / "verification.json"))
    monkeypatch.setenv("ALE_VERDICT_PATH", str(tmp_path / "rewards.json"))
    return submission, evaluator, tmp_path / "rewards.json"


def test_missing_submission_scores_zero_even_if_evaluator_missing(paths):
    _, _, rewards = paths
    verify.main()
    assert json.loads(rewards.read_text())["rewards"]["overall"] == 0.0


@pytest.mark.parametrize("kind", ["directory", "file"])
def test_existing_submission_without_evaluator_raises(paths, kind):
    submission, _, _ = paths
    if kind == "directory":
        submission.mkdir()
    else:
        submission.touch()
    with pytest.raises(RuntimeError, match="evaluator is missing"):
        verify.main()


def test_evaluator_directory_reaches_launcher(paths, monkeypatch):
    submission, evaluator, rewards = paths
    submission.mkdir()
    (evaluator / "evaluate.py").mkdir(parents=True)
    monkeypatch.setattr(verify.subprocess, "run", lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout="{}"))
    verify.main()
    assert json.loads(rewards.read_text())["rewards"]["overall"] == 0.0
