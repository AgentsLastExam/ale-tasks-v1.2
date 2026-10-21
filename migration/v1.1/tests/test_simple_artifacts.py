"""Current task contract tests; no historical selection API or private assets needed."""
import ast
import importlib.util
import json
import sys
import types
from pathlib import Path

import pytest
import yaml

from ale.run.tasksets.manifest import load_tasks

ROOT = Path(__file__).resolve().parents[3]
INVENTORY = json.loads((ROOT / 'migration/v1.1/inventory.json').read_text())
ACTIVE = [item['task_id'] for item in INVENTORY['tasks'] if item['planned_environment'] != 'deferred-gpu']


@pytest.mark.parametrize('task_id', ACTIVE)
def test_active_task_uses_only_artifacts_and_loads(task_id):
    path = ROOT / 'tasks' / task_id
    manifest = yaml.safe_load((path / 'task.yaml').read_text())
    assert not [key for key in manifest if key.startswith('artifact_')]
    assert load_tasks(path)


def go_selector(output):
    # Candidate selection is tested independently of parsing/scoring dependencies.
    file = ROOT / 'tasks/computing_math/go_game_reconstruction_1/verify/verify.py'
    tree = ast.parse(file.read_text())
    function = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'candidate_path')
    namespace = {'Path': Path, 'OUTPUT': output}
    exec(compile(ast.Module(body=[function], type_ignores=[]), str(file), 'exec'), namespace)
    return namespace['candidate_path']()


@pytest.mark.parametrize('case', ['preferred', 'directory', 'single', 'ambiguous', 'fallback', 'link', 'broken', 'cycle'])
def test_go_selection_uses_live_files_without_snapshot_metadata(tmp_path, case):
    preferred = tmp_path / 'reconstructed_game.sgf'
    other = tmp_path / 'other.sgf'
    other.write_text('synthetic')
    expected = other
    if case == 'preferred': preferred.write_text('synthetic'); expected = preferred
    elif case == 'directory': preferred.mkdir(); expected = preferred
    elif case == 'ambiguous': (tmp_path / 'second.sgf').write_text('synthetic'); expected = None
    elif case == 'fallback':
        (tmp_path / 'second.sgf').write_text('synthetic')
        expected = tmp_path / 'ground-truth.sgf'; expected.write_text('synthetic')
    elif case == 'link': preferred.symlink_to(other); expected = preferred
    elif case == 'broken': (tmp_path / 'broken.sgf').symlink_to('absent')
    elif case == 'cycle': (tmp_path / 'cycle.sgf').symlink_to('cycle.sgf')
    assert go_selector(tmp_path) == expected


def test_sap_verifier_selects_regular_files_itself(tmp_path, monkeypatch):
    file = ROOT / 'tasks/health_medicine/healthcare_sap_group_sequential_nsclc/verify/verify.py'
    observed = {}
    scorer = types.ModuleType('score_outputs')
    def evaluate_output_bundle(**kwargs):
        observed.update(kwargs)
        return {'score': 0.0}
    scorer.evaluate_output_bundle = evaluate_output_bundle
    monkeypatch.setitem(sys.modules, 'score_outputs', scorer)
    spec = importlib.util.spec_from_file_location('sap_simple_contract', file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    output = tmp_path / 'output'; output.mkdir()
    (output / 'regular').write_bytes(b'payload')
    (output / 'alias').symlink_to('regular')
    (output / 'directory').mkdir()
    reference = tmp_path / 'reference'; reference.write_bytes(b'{}')
    module.OUTPUT, module.REFERENCE = output, reference
    monkeypatch.setenv('ALE_VERIFICATION_PATH', str(tmp_path / 'verification.json'))
    monkeypatch.setenv('ALE_VERDICT_PATH', str(tmp_path / 'verdict.json'))
    module.main()
    assert observed['output_files'] == {'regular': b'payload'}
    for task in ('computing_math/go_game_reconstruction_1', 'health_medicine/healthcare_sap_group_sequential_nsclc'):
        assert yaml.safe_load((ROOT / 'tasks' / task / 'task.yaml').read_text())['verify'] == {'environment_mode': 'shared'}
