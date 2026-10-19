"""Check solver input replay and the original verifier response handling."""

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


VERIFY_PATH = Path(__file__).resolve().parents[1] / 'verify.py'
spec = importlib.util.spec_from_file_location('ranking_verify', VERIFY_PATH)
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


@pytest.fixture
def files(tmp_path, monkeypatch):
    output = tmp_path / 'output'
    input_dir = tmp_path / 'input'
    output.mkdir()
    input_dir.mkdir()
    (input_dir / 'instruction.md').write_text('solver-modified input')
    (tmp_path / 'verify_safe_recover.py').write_text('# fixture\n')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(verify, 'OUTPUT', output)
    monkeypatch.setattr(verify, 'INPUT', input_dir)
    monkeypatch.setattr(verify.pwd, 'getpwnam', lambda _: SimpleNamespace(pw_uid=0, pw_gid=0))
    monkeypatch.setattr(verify.os, 'chown', lambda *args, **kwargs: None)
    monkeypatch.setenv('ALE_VERIFICATION_PATH', str(tmp_path / 'verification.json'))
    monkeypatch.setenv('ALE_VERDICT_PATH', str(tmp_path / 'rewards.json'))
    return output, tmp_path / 'rewards.json'


def score(files):
    verify.main()
    return json.loads(files[1].read_text())['rewards']['overall']


def test_missing_candidate_scores_zero(files):
    assert score(files) == 0.0


def test_candidate_directory_scores_zero(files, monkeypatch):
    (files[0] / 'safe_recover.py').mkdir()
    monkeypatch.setattr(verify.subprocess, 'run', lambda *args, **kwargs: pytest.fail('started scoring'))
    assert score(files) == 0.0


def test_missing_input_directory_scores_zero(files, monkeypatch):
    (files[0] / 'safe_recover.py').write_text('# candidate\n')
    (verify.INPUT / 'instruction.md').unlink()
    verify.INPUT.rmdir()
    monkeypatch.setattr(verify.subprocess, 'run', lambda *args, **kwargs: pytest.fail('started scoring'))
    assert score(files) == 0.0


@pytest.mark.parametrize('stdout, stderr, returncode, expected', [
    ('{"score": 0.72}', '', 0, 0.72),
    ('runtime log\n{"score": 0.6}', '', 0, 0.6),
    ('{\n  "score": 0.72\n}', 'runtime warning', 0, 0.0),
    ('{"score": 0.72}', '', 1, 0.0),
])
def test_original_parser_uses_solver_input(files, monkeypatch, stdout, stderr, returncode, expected):
    (files[0] / 'safe_recover.py').write_text('# candidate\n')

    def run(*args, **kwargs):
        scratch = Path(kwargs['cwd'])
        assert (scratch / 'input/instruction.md').read_text() == 'solver-modified input'
        assert kwargs['timeout'] == 480
        return SimpleNamespace(stdout=stdout, stderr=stderr, returncode=returncode)

    monkeypatch.setattr(verify.subprocess, 'run', run)
    assert score(files) == expected
