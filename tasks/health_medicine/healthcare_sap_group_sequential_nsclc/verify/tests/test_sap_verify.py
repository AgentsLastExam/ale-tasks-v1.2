"""Check the released SAP evaluator's missing-input and error behavior."""

import importlib.util
import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest


VERIFY = Path(__file__).resolve().parents[1]
scorer_spec = importlib.util.spec_from_file_location('sap_score', VERIFY / 'score_outputs.py')
scorer = importlib.util.module_from_spec(scorer_spec)
scorer_spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location('sap_verify', VERIFY / 'verify.py')
verify = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {'score_outputs': scorer}):
    spec.loader.exec_module(verify)


@pytest.fixture
def paths(tmp_path, monkeypatch):
    output = tmp_path / 'output'
    reference = tmp_path / 'reference.json'
    monkeypatch.setattr(verify, 'OUTPUT', output)
    monkeypatch.setattr(verify, 'REFERENCE', reference)
    monkeypatch.setenv('ALE_VERIFICATION_PATH', str(tmp_path / 'verification.json'))
    monkeypatch.setenv('ALE_VERDICT_PATH', str(tmp_path / 'rewards.json'))
    return output, reference, tmp_path / 'rewards.json'


def test_missing_output_directory_scores_zero(paths):
    output, reference, rewards = paths
    reference.write_text('{}')
    verify.main()
    assert json.loads(rewards.read_text())['rewards']['overall'] == 0.0


def test_missing_reference_scores_zero(paths):
    _, _, rewards = paths
    verify.main()
    assert json.loads(rewards.read_text())['rewards']['overall'] == 0.0


def test_invalid_reference_error_is_not_converted_to_zero(paths):
    output, reference, _ = paths
    output.mkdir()
    for name in scorer.REQUIRED_FILES:
        (output / name).write_text('present')
    reference.write_text('invalid JSON')
    with pytest.raises(json.JSONDecodeError):
        verify.main()
