"""Verify the v1.1 entrypoint's score and scorer-failure handling."""

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


VERIFY_PATH = Path(__file__).resolve().parents[1] / 'verify.py'
spec = importlib.util.spec_from_file_location('prostate_verify', VERIFY_PATH)
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


@pytest.fixture
def files(tmp_path, monkeypatch):
    output = tmp_path / 'output'
    output.mkdir()
    monkeypatch.setattr(verify, 'OUTPUT', output)
    monkeypatch.setattr(verify, 'REFERENCE', tmp_path / 'absent-reference')
    monkeypatch.setenv('ALE_VERIFICATION_PATH', str(tmp_path / 'verification.json'))
    monkeypatch.setenv('ALE_VERDICT_PATH', str(tmp_path / 'rewards.json'))
    return output, tmp_path / 'rewards.json'


def score(files):
    verify.main()
    return json.loads(files[1].read_text())['rewards']['overall']


def test_missing_dicom_scores_zero_without_reference(files, monkeypatch):
    monkeypatch.setattr(verify.subprocess, 'run', lambda *args, **kwargs: pytest.fail('started scorer'))
    assert score(files) == 0.0


@pytest.mark.parametrize('payload, returncode, expected', [
    ({'pass': True, 'total_score': 81}, 0, 1.0),
    ({'pass': True, 'total_score': 69}, 0, 0.0),
    ({'pass': False, 'total_score': 95}, 0, 0.0),
    ({'pass': True, 'total_score': 81}, 1, 0.0),
    (None, 0, 0.0),
    ('{', 0, 0.0),
    ('null', 0, 0.0),
])
def test_original_score_gates_and_scorer_failures(files, monkeypatch, payload, returncode, expected):
    for name in ('RTPLAN.dcm', 'RTDOSE.dcm', 'RTSTRUCT_corrected.dcm'):
        (files[0] / name).touch()

    def run(argv, **kwargs):
        if payload is not None:
            Path(argv[-1]).write_text(payload if isinstance(payload, str) else json.dumps(payload))
        return SimpleNamespace(returncode=returncode)

    monkeypatch.setattr(verify.subprocess, 'run', run)
    assert score(files) == expected
