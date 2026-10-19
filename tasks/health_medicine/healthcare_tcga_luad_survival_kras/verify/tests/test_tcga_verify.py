"""Preserve the released TCGA evaluator's missing-output and reference gates."""

import importlib.util
import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest


VERIFY = Path(__file__).resolve().parents[1]
scorer_spec = importlib.util.spec_from_file_location('tcga_luad_score', VERIFY / 'score_outputs.py')
scorer = importlib.util.module_from_spec(scorer_spec)
with patch.dict(sys.modules, {'tcga_luad_score': scorer}):
    scorer_spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location('tcga_luad_verify', VERIFY / 'verify.py')
verify = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {'score_outputs': scorer}):
    spec.loader.exec_module(verify)


@pytest.fixture
def paths(tmp_path, monkeypatch):
    output, reference = tmp_path / 'output', tmp_path / 'reference'
    monkeypatch.setattr(verify, 'OUTPUT', output)
    monkeypatch.setattr(verify, 'REFERENCE', reference)
    monkeypatch.setenv('ALE_VERIFICATION_PATH', str(tmp_path / 'verification.json'))
    monkeypatch.setenv('ALE_VERDICT_PATH', str(tmp_path / 'rewards.json'))
    return output, reference, tmp_path / 'rewards.json'


def test_missing_output_precedes_missing_reference(paths):
    _, _, rewards = paths
    verify.main()
    assert json.loads(rewards.read_text())['rewards']['overall'] == 0.0


def test_missing_reference_is_evaluator_error(paths):
    output, _, _ = paths
    output.mkdir()
    for name in scorer.REQUIRED_FILES:
        (output / name).touch()
    with pytest.raises(RuntimeError, match='evaluator-controlled reference missing'):
        verify.main()


@pytest.mark.parametrize('index', [0, -1])
def test_directory_in_place_of_required_file_is_evaluator_error(paths, index):
    output, _, _ = paths
    output.mkdir()
    (output / scorer.REQUIRED_FILES[index]).mkdir()
    with pytest.raises(IsADirectoryError):
        verify.main()
