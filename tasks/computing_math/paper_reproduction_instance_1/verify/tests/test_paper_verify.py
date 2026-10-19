"""Keep the original missing-output and missing-reference grading order."""

import importlib.util
import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest


VERIFY_DIR = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('paper_score_outputs', VERIFY_DIR / 'score_outputs.py')
scorer = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {'paper_score_outputs': scorer}):
    spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location('paper_verify', VERIFY_DIR / 'verify.py')
verify = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {'score_outputs': scorer}):
    spec.loader.exec_module(verify)


@pytest.mark.parametrize('empty', [False, True])
def test_missing_or_empty_output_scores_zero_without_reference(tmp_path, monkeypatch, empty):
    output = tmp_path / 'results.json'
    if empty:
        output.touch()
    monkeypatch.setattr(verify, 'OUTPUT', output)
    monkeypatch.setattr(verify, 'REFERENCE', tmp_path / 'missing-gold.json')
    monkeypatch.setenv('ALE_VERIFICATION_PATH', str(tmp_path / 'verification.json'))
    monkeypatch.setenv('ALE_VERDICT_PATH', str(tmp_path / 'rewards.json'))
    verify.main()
    assert json.loads((tmp_path / 'rewards.json').read_text())['rewards']['overall'] == 0.0


def test_present_output_with_missing_reference_raises(tmp_path, monkeypatch):
    output = tmp_path / 'results.json'
    output.write_text('{}')
    monkeypatch.setattr(verify, 'OUTPUT', output)
    monkeypatch.setattr(verify, 'REFERENCE', tmp_path / 'missing-gold.json')
    with pytest.raises(FileNotFoundError):
        verify.main()
