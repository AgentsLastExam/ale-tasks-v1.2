"""Check routing and failure semantics around v1.1's trusted runtime evaluator."""

import hashlib
import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / "verify"))
spec = importlib.util.spec_from_file_location("category_verify", TASK / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    output = tmp_path / "output"
    shutil.copytree(TASK / "oracle/assets", output)
    scenarios = tmp_path / "test_scenarios_L3.json"
    shutil.copyfile(TASK / "verify/assets/test_scenarios_L3.json", scenarios)
    monkeypatch.setattr(verify, "OUTPUT", output)
    monkeypatch.setattr(verify, "SCENARIOS", scenarios)
    return output


def test_missing_output_scores_zero_without_runtime(sandbox):
    (sandbox / "design_decisions.md").unlink()
    assert verify.evaluate() == 0.0


def test_missing_trusted_scenarios_is_infrastructure_failure(sandbox, monkeypatch, tmp_path):
    monkeypatch.setattr(verify, "SCENARIOS", tmp_path / "missing.json")
    with pytest.raises(RuntimeError, match="scenario manifest is missing"):
        verify.evaluate()


def test_candidate_failure_receipt_binds_candidate_and_scenarios(sandbox, monkeypatch):
    from legacy import runtime_validation, score_output_bundle

    def failure(*args, **kwargs):
        raise runtime_validation.CandidateFailure("invalid candidate")

    seen = {}

    def scorer(**kwargs):
        seen.update(kwargs["trusted_runtime"])
        return {"score": 0.0}

    monkeypatch.setattr(runtime_validation, "run_suite", failure)
    monkeypatch.setattr(score_output_bundle, "score_output_bundle", scorer)
    assert verify.evaluate() == 0.0
    manifest = json.loads(verify.SCENARIOS.read_text())
    assert seen == {
        "candidate_failure": "invalid candidate",
        "authority": "evaluator_owned_flowable",
        "bpmn_sha256": hashlib.sha256(
            (sandbox / "modified_process.bpmn20.xml").read_bytes()
        ).hexdigest(),
        "manifest_sha256": hashlib.sha256(
            json.dumps(manifest, sort_keys=True).encode()
        ).hexdigest(),
    }


def test_runtime_infrastructure_failure_is_not_a_zero(sandbox, monkeypatch):
    from legacy import runtime_validation

    def unavailable(*args, **kwargs):
        raise runtime_validation.EvaluationError("Flowable unavailable")

    monkeypatch.setattr(runtime_validation, "run_suite", unavailable)
    with pytest.raises(runtime_validation.EvaluationError, match="Flowable unavailable"):
        verify.evaluate()
