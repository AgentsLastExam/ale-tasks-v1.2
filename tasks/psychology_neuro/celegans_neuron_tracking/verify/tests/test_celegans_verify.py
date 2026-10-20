"""Check the original contract gate and noisy scoring output handling."""

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


VERIFY_PATH = Path(__file__).resolve().parents[1] / 'verify.py'
spec = importlib.util.spec_from_file_location('celegans_verify', VERIFY_PATH)
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


@pytest.fixture
def files(tmp_path, monkeypatch):
    output = tmp_path / '137.h5'
    input_file = tmp_path / 'input.h5'
    runtime_project = tmp_path / 'pyproject.toml'
    runtime_lock = tmp_path / 'uv.lock'
    reference = tmp_path / 'truth.h5'
    scorer = tmp_path / 'evaluate.py'
    monkeypatch.setattr(verify, 'OUTPUT', output)
    monkeypatch.setattr(verify, 'INPUT', input_file)
    monkeypatch.setattr(verify, 'RUNTIME_PROJECT', runtime_project)
    monkeypatch.setattr(verify, 'RUNTIME_LOCK', runtime_lock)
    monkeypatch.setattr(verify, 'GT', reference)
    monkeypatch.setattr(verify, 'SCORER', scorer)
    for path in (input_file, runtime_project, runtime_lock, reference, scorer):
        path.touch()
    monkeypatch.setenv('ALE_VERIFICATION_PATH', str(tmp_path / 'verification.json'))
    monkeypatch.setenv('ALE_VERDICT_PATH', str(tmp_path / 'rewards.json'))
    return output, tmp_path / 'rewards.json'


def result(stdout, returncode=0):
    return SimpleNamespace(stdout=stdout, stderr='', returncode=returncode)


def score(files):
    verify.main()
    return json.loads(files[1].read_text())['rewards']['overall']


def test_missing_output_scores_zero(files):
    assert score(files) == 0.0


@pytest.mark.parametrize('required', ['INPUT', 'RUNTIME_PROJECT', 'RUNTIME_LOCK', 'GT', 'SCORER'])
def test_missing_original_evaluation_input_scores_zero(files, monkeypatch, required):
    files[0].touch()
    getattr(verify, required).unlink()
    monkeypatch.setattr(verify.subprocess, 'run', lambda *args, **kwargs: pytest.fail('started scoring'))
    assert score(files) == 0.0


@pytest.mark.parametrize('contract', [
    result('not JSON'),
    result('{"ok": false}'),
    result('{"ok": true}', returncode=1),
])
def test_contract_failure_scores_zero_without_scoring(files, monkeypatch, contract):
    files[0].touch()
    calls = []

    def run(*args, **kwargs):
        calls.append(args)
        return contract

    monkeypatch.setattr(verify.subprocess, 'run', run)
    assert score(files) == 0.0
    assert len(calls) == 1


@pytest.mark.parametrize('scoring, expected', [
    (result('runtime log\n{"final": 0.72}\ncompleted'), 0.72),
    (result('{"final": 0.72}', returncode=1), 0.0),
    (result('no result'), 0.0),
])
def test_original_json_extraction_and_score_errors(files, monkeypatch, scoring, expected):
    files[0].touch()
    results = iter([result('contract log\n{"ok": true}\n'), scoring])
    monkeypatch.setattr(verify.subprocess, 'run', lambda *args, **kwargs: next(results))
    assert score(files) == expected


def test_uv_uses_restored_project_and_shared_scratch(files, monkeypatch):
    files[0].touch()
    calls = []

    def run(command, **kwargs):
        calls.append((command, kwargs))
        return result('{"ok": true}' if len(calls) == 1 else '{"final": 0.72}')

    monkeypatch.setattr(verify.subprocess, 'run', run)
    assert score(files) == 0.72
    assert len(calls) == 2
    for command, kwargs in calls:
        assert command[:5] == ['uv', 'run', '--frozen', '--project', str(verify.RUNTIME_PROJECT.parent)]
        assert kwargs['timeout'] == 1800
    assert calls[0][1]['env']['UV_PROJECT_ENVIRONMENT'] == calls[1][1]['env']['UV_PROJECT_ENVIRONMENT']
    assert calls[0][1]['env']['UV_CACHE_DIR'] == calls[1][1]['env']['UV_CACHE_DIR']


def test_runtime_timeout_scores_zero(files, monkeypatch):
    files[0].touch()

    def run(*args, **kwargs):
        raise verify.subprocess.TimeoutExpired('uv', 1800)

    monkeypatch.setattr(verify.subprocess, 'run', run)
    assert score(files) == 0.0
