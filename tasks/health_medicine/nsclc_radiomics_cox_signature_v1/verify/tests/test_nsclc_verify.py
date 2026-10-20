"""Check the v1.1 scorer's output and verifier-failure behavior."""

import importlib.util
import json
from pathlib import Path
from unittest.mock import patch

import pytest


VERIFY_DIR = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('nsclc_verify_outputs', VERIFY_DIR / 'verify_outputs.py')
scorer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location('nsclc_verify', VERIFY_DIR / 'verify.py')
verify = importlib.util.module_from_spec(spec)
with patch.dict('sys.modules', {'verify_outputs': scorer}):
    spec.loader.exec_module(verify)


@pytest.fixture
def files(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(verify, 'ROOT', tmp_path / 'task')
    monkeypatch.setenv('ALE_VERIFICATION_PATH', str(tmp_path / 'verification.json'))
    monkeypatch.setenv('ALE_VERDICT_PATH', str(tmp_path / 'rewards.json'))
    output = tmp_path / 'task/output'
    reference = tmp_path / 'assets/reference'
    output.mkdir(parents=True)
    reference.mkdir(parents=True)
    return output, reference, tmp_path / 'rewards.json'


def score(files):
    verify.main()
    return json.loads(files[2].read_text())['rewards']['overall']


def test_missing_output_scores_zero_even_without_reference(files):
    assert score(files) == 0.0


@pytest.mark.parametrize('truth', [None, 'PatientID,survival_time_days,deadstatus.event\na,invalid,1\n'])
def test_broken_reference_scores_zero_when_original_command_fails(files, truth):
    output, reference, _ = files
    (output / 'risk_scores.csv').write_text('PatientID,risk_score\na,2\n')
    if truth is not None:
        (reference / 'ground_truth.csv').write_text(truth)
    assert score(files) == 0.0


@pytest.mark.parametrize('risks, expected', [
    ('PatientID,risk_score\na,3\nb,2\nc,1\n', 1.0),
    ('PatientID,risk_score\na,1\nb,2\nc,3\n', 0.0),
    ('PatientID,risk_score\na,NaN\nb,2\nc,1\n', 0.0),
])
def test_original_score_and_invalid_candidate(files, risks, expected):
    output, reference, _ = files
    (reference / 'ground_truth.csv').write_text(
        'PatientID,survival_time_days,deadstatus.event\na,10,1\nb,20,1\nc,30,1\n'
    )
    (output / 'risk_scores.csv').write_text(risks)
    assert score(files) == expected


def test_oversized_candidate_id_keeps_original_zero_score(files):
    output, reference, _ = files
    (reference / 'ground_truth.csv').write_text(
        'PatientID,survival_time_days,deadstatus.event\na,10,1\n'
    )
    (output / 'risk_scores.csv').write_text('PatientID,risk_score\n' + 'x' * 70000 + ',1\n')
    original = scorer.verify(output, reference)
    assert original['score'] == 0.0
    assert len(original['reason']) > 65536
    assert score(files) == original['score']
