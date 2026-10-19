"""Check the IDP wrapper's original evaluator error and score gates."""

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


VERIFY = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('idp_verify', VERIFY / 'verify.py')
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


@pytest.fixture
def paths(tmp_path, monkeypatch):
    output, reference = tmp_path / 'output.csv', tmp_path / 'reference.csv'
    monkeypatch.setattr(verify, 'OUTPUT', output)
    monkeypatch.setattr(verify, 'REFERENCE', reference)
    monkeypatch.setenv('ALE_VERIFICATION_PATH', str(tmp_path / 'verification.json'))
    monkeypatch.setenv('ALE_VERDICT_PATH', str(tmp_path / 'rewards.json'))
    monkeypatch.chdir(VERIFY)
    return output, reference, tmp_path / 'rewards.json'


def test_missing_reference_is_evaluator_error(paths):
    with pytest.raises(RuntimeError, match='reference missing'):
        verify.main()


def test_missing_output_scores_zero(paths):
    _, reference, rewards = paths
    reference.write_text('Method,Total,CS,JC,NOE/PRE\n' + ''.join(
        f'Model{i},0.5,0.5,0.5,0.5\n' for i in range(1, 6)
    ))
    verify.main()
    assert json.loads(rewards.read_text())['rewards']['overall'] == 0.0


@pytest.mark.parametrize('payload', ['{}', '{', '{"score": NaN}', '{"score": 2}'])
def test_invalid_scorer_result_is_evaluator_error(paths, monkeypatch, payload):
    _, reference, _ = paths
    reference.touch()
    monkeypatch.setattr(verify.subprocess, 'run', lambda *args, **kwargs: SimpleNamespace(
        returncode=0, stdout=payload, stderr='',
    ))
    with pytest.raises(RuntimeError, match='Could not parse valid IDP evaluator result'):
        verify.main()
