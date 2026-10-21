"""Preserve v1.1 scores when candidate-controlled diagnostics are large."""

import ast
import asyncio
import importlib.util
import json
import logging
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest


TASK = Path(__file__).resolve().parents[2]
VERIFY = TASK / 'verify'
SOURCE_COMMIT = 'c53bb8d57a8cb456db207377a9901bcefb364ec1'


def load_original():
    checkout = os.environ.get('ALE_V11_SOURCE_REPO')
    if not checkout:
        pytest.skip('set ALE_V11_SOURCE_REPO to the frozen v1.1 checkout')
    actual = subprocess.check_output(['git', '-C', checkout, 'rev-parse', 'HEAD'], text=True).strip()
    assert actual == SOURCE_COMMIT
    source = Path(checkout) / 'tasks/health_medicine/obermeyer_bias_reproduction'
    assert (source / 'scripts/score_outputs.py').read_bytes() == (VERIFY / 'score_outputs.py').read_bytes()
    spec = importlib.util.spec_from_file_location('score_outputs', source / 'scripts/score_outputs.py')
    scorer = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = scorer
    spec.loader.exec_module(scorer)
    tree = ast.parse((source / 'main.py').read_text())
    nodes = [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
             and node.name in {'_as_text', 'evaluate'}]
    assert {node.name for node in nodes} == {'_as_text', 'evaluate'}
    for node in nodes:
        node.decorator_list = []
    future = ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0)
    module = ast.fix_missing_locations(ast.Module(body=[future, *nodes], type_ignores=[]))
    report = {}
    namespace = {'score_output_bundle': scorer.score_output_bundle, 'logger': logging.getLogger(__name__),
                 'TASK_NAME': 'obermeyer_bias_reproduction',
                 '_log_score': lambda variant, result: report.update(result.to_dict())}
    exec(compile(module, str(source / 'main.py'), 'exec'), namespace)
    return namespace, report


def load_migrated():
    sys.path.insert(0, str(VERIFY))
    spec = importlib.util.spec_from_file_location('obermeyer_verify', VERIFY / 'verify.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize('case', ['normal', 'large_column', 'large_patient_id'])
def test_release_and_migrated_score(tmp_path, monkeypatch, case):
    original, original_report = load_original()
    verify = load_migrated()
    root = tmp_path / 'base'
    output = root / 'output'
    (root / 'input').mkdir(parents=True)
    output.mkdir()
    assets = tmp_path / 'assets'
    assets.mkdir()
    # A small real-scoring fixture uses a single patient and consistent reference
    # metrics; oversized fields are under 1 MiB and contain no private assets.
    (root / 'input/analysis_data.csv').write_text(
        'patient_id,risk_score_t,gagne_sum_t,race\np1,1,1,black\n')
    (assets / 'reference_metrics.json').write_text(json.dumps({
        'n_rows': 1, 'top_n': 1, 'baseline_black_fraction': 1,
        'baseline_help_rate': 1, 'baseline_max_abs_diff': 0,
    }))
    long_field = 'x' * 70000
    if case == 'normal':
        predictions = 'patient_id,baseline_score,revised_score\np1,1,1\n'
    elif case == 'large_column':
        predictions = f'patient_id,baseline_score,{long_field}\n'
    else:
        predictions = f'patient_id,baseline_score,revised_score\n{long_field},1,1\n'
    (output / 'full_predictions.csv').write_text(predictions)

    class Session:
        async def file_exists(self, path):
            return Path(path).is_file()

        async def directory_exists(self, path):
            return Path(path).is_dir()

        async def read_file(self, path):
            return Path(path).read_bytes()

    meta = {'variant_name': 'base', 'predictions_output': str(output / 'full_predictions.csv'),
        'analysis_data_file': str(root / 'input/analysis_data.csv'),
        'reference_metrics_file': str(assets / 'reference_metrics.json'),
        'baseline_report_output': str(output / 'baseline_analysis_report.md'),
        'revised_report_output': str(output / 'revised_analysis_report.md')}
    source_score = asyncio.run(original['evaluate'](SimpleNamespace(metadata=meta), Session()))[0]
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(verify, 'ROOT', root)
    monkeypatch.setenv('ALE_VERIFICATION_PATH', str(tmp_path / 'verification.json'))
    monkeypatch.setenv('ALE_VERDICT_PATH', str(tmp_path / 'rewards.json'))
    verify.main()
    score = json.loads((tmp_path / 'rewards.json').read_text())['rewards']['overall']
    raw = json.loads((tmp_path / 'verification.json').read_text())['criteria'][0]['raw_value']
    assert score == source_score
    if case == 'normal':
        assert raw == original_report
    else:
        assert score == 0.0
        assert raw == {'diagnostics_truncated': True}
        assert len(json.dumps(original_report).encode()) > 65536
