"""Check the released NHANES evaluator's missing-input and error behavior."""

import csv
import importlib.util
import io
import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest


VERIFY = Path(__file__).resolve().parents[1]
scorer_spec = importlib.util.spec_from_file_location('nhanes_score', VERIFY / 'score_outputs.py')
scorer = importlib.util.module_from_spec(scorer_spec)
with patch.dict(sys.modules, {'nhanes_score': scorer}):
    scorer_spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location('nhanes_verify', VERIFY / 'verify.py')
verify = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {'score_outputs': scorer}):
    spec.loader.exec_module(verify)


@pytest.fixture
def paths(tmp_path, monkeypatch):
    output, reference = tmp_path / 'output', tmp_path / 'reference'
    output.mkdir()
    reference.mkdir()
    monkeypatch.setattr(verify, 'OUTPUT', output)
    monkeypatch.setattr(verify, 'REFERENCE', reference)
    monkeypatch.setenv('ALE_VERIFICATION_PATH', str(tmp_path / 'verification.json'))
    monkeypatch.setenv('ALE_VERDICT_PATH', str(tmp_path / 'rewards.json'))
    return output, reference, tmp_path / 'rewards.json'


def csv_text(columns, rows):
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator='\n')
    writer.writerow(columns)
    writer.writerows(rows)
    return stream.getvalue()


def test_missing_outputs_score_zero(paths):
    _, _, rewards = paths
    verify.main()
    assert json.loads(rewards.read_text())['rewards']['overall'] == 0.0


def test_scorer_numeric_error_is_not_converted_to_zero(paths):
    output, reference, _ = paths
    for directory, age in ((output, 'invalid'), (reference, '1')):
        row = ['1', age] + ['0'] * (len(scorer.SUBSET_COLUMNS) - 2)
        (directory / 'hpyl_nsaid_subset.csv').write_text(csv_text(scorer.SUBSET_COLUMNS, [row]))
        (directory / 'sensitivity_summary.csv').write_text(csv_text(scorer.SUMMARY_COLUMNS, []))
    with pytest.raises(ValueError):
        verify.main()
