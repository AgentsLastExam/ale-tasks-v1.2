"""Preserve the original phonon evaluator's scorer-error handling."""

import importlib.util
import json
import sys
import types
from pathlib import Path
from unittest.mock import patch


VERIFY = Path(__file__).resolve().parents[1] / 'verify.py'
spec = importlib.util.spec_from_file_location('phonon_verify', VERIFY)
verify = importlib.util.module_from_spec(spec)
scorer = types.ModuleType('verify_outputs')
scorer.evaluate_output_tree = lambda *_: {'score': 1.0}
with patch.dict(sys.modules, {'verify_outputs': scorer}):
    spec.loader.exec_module(verify)


def test_scorer_failure_scores_zero(tmp_path, monkeypatch):
    def fail(*args):
        raise RuntimeError('scorer failed')

    monkeypatch.setattr(verify, 'evaluate_output_tree', fail)
    monkeypatch.setenv('ALE_VERIFICATION_PATH', str(tmp_path / 'verification.json'))
    monkeypatch.setenv('ALE_VERDICT_PATH', str(tmp_path / 'rewards.json'))
    verify.main()
    assert json.loads((tmp_path / 'rewards.json').read_text())['rewards']['overall'] == 0.0
