"""Compare frozen OpenROAD evaluate and ALE evaluate with synthetic scorer output.

Neither the OpenROAD flow nor a VM is run. --source-repo supplies Git objects
for the fixed original commit; mocked command runners return each payload.
"""
import argparse
import ast
import asyncio
import importlib.util
import json
import logging
import math
import os
import shlex
import subprocess
import sys
import tempfile
import types
from pathlib import Path
from unittest.mock import patch

COMMIT = 'c53bb8d57a8cb456db207377a9901bcefb364ec1'
TASK = 'engineering/openroad_sky130_ibex_pnr_signoff'
REPO = Path(__file__).resolve().parents[3]
MIGRATED = REPO / 'tasks' / TASK


def original_evaluate(source_repo, stdout):
    raw = subprocess.check_output(['git', '-C', str(source_repo), 'show', f'{COMMIT}:tasks/{TASK}/main.py'])
    tree = ast.parse(raw)
    names = {'evaluate', '_parse_json_stdout', '_run_command'}
    selected = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in names]
    assert {n.name for n in selected} == names
    for node in selected:
        node.decorator_list = []
    module = ast.Module(body=[ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0), *selected], type_ignores=[])
    async def background(*args, **kwargs):
        return stdout, ''
    namespace = {'json': json, 'math': math, 'shlex': shlex, 'logger': logging.getLogger('openroad_probe'),
                 'EVAL_TMP_DIR': '/tmp/openroad-probe', '_read_script': lambda name: 'test',
                 '_run_verifier_background': background}
    exec(compile(ast.fix_missing_locations(module), '<frozen main.py>', 'exec'), namespace)
    return namespace['evaluate']


class Session:
    def __init__(self):
        self.interface = self
    async def file_exists(self, path):
        return Path(path).is_file()
    async def directory_exists(self, path):
        return Path(path).is_dir()
    async def create_dir(self, path):
        pass
    async def run_command(self, command, check=False):
        return {'return_code': 0, 'stdout': '/tmp/openroad-probe/run_test\n'}
    async def write_file(self, path, data):
        pass


def load_ale():
    ale = types.ModuleType('ale_verify')
    ale.CheckResult = ale.Verification = object
    spec = importlib.util.spec_from_file_location('openroad_probe_verify', MIGRATED / 'verify/verify.py')
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {'ale_verify': ale}):
        spec.loader.exec_module(module)
    return module


def outcome(call):
    try:
        return ('score', call())
    except RuntimeError:
        return ('error',)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-repo', type=Path, required=True)
    args = parser.parse_args()
    ale = load_ale()
    cases = [
        ('valid', '{"normalized_score": 0.5}', ('score', 0.5)),
        ('pretty JSON', '{\n "normalized_score": 1.0\n}', ('score', 1.0)),
        ('logged JSON', 'log\n{"normalized_score":0.25}\nfinished', ('score', 0.25)),
        ('bool', '{"normalized_score":true}', ('error',)),
        ('string', '{"normalized_score":"0.5"}', ('error',)),
        ('NaN diagnostic', '{"normalized_score":0.5,"detail":NaN}', ('score', 0.5)),
        ('Infinity diagnostic', '{"normalized_score":0.5,"detail":Infinity}', ('score', 0.5)),
        ('large diagnostic', json.dumps({'normalized_score':0.5,'detail':'x' * 70000}), ('score', 0.5)),
        ('bad total', '{"normalized_score":0.5,"total_score":"bad"}', ('error',)),
        ('overflowing score', '{"normalized_score":' + '9' * 400 + '}', ('error',)),
        ('overflowing total', '{"normalized_score":0.5,"total_score":' + '9' * 400 + '}', ('error',)),
        ('boolean total', '{"normalized_score":0.5,"total_score":true}', ('score', 0.5)),
        ('nonfinite score', '{"normalized_score":NaN}', ('error',)),
        ('non-object', '[0.5]', ('error',)),
        ('out of range', '{"normalized_score":1.5}', ('error',)),
        ('malformed', 'not json', ('error',)),
    ]
    with tempfile.TemporaryDirectory(prefix='openroad-protocol-') as directory:
        root = Path(directory)
        reference = root / 'reference'; reference.mkdir()
        for name in ('frozen_hashes.json', 'reference_metrics.json', 'starter_project.zip'):
            (reference / name).write_text('fixture')
        output = root / 'output'; output.mkdir()
        scorer = root / 'scorer.py'; scorer.write_text('fixture')
        ale.OUTPUT, ale.REFERENCE, ale.SCORER = output, reference, scorer
        meta = {'variant_name': 'base', 'reference_dir': str(reference),
                'reference_frozen_hashes': str(reference / 'frozen_hashes.json'),
                'reference_metrics': str(reference / 'reference_metrics.json'),
                'reference_starter_zip': str(reference / 'starter_project.zip'),
                'remote_output_dir': str(output), 'output_dir_name': 'output'}
        for name, stdout, expected in cases:
            old = original_evaluate(args.source_repo, stdout)
            original = outcome(lambda: asyncio.run(old(types.SimpleNamespace(metadata=meta), Session()))[0])
            def fake_run(argv, **kwargs):
                return types.SimpleNamespace(returncode=0, stdout=stdout, stderr='')
            with patch.object(ale.subprocess, 'run', fake_run):
                migrated = outcome(lambda: float(ale.evaluate()['normalized_score']))
            assert original == migrated == expected, (name, original, migrated, expected)
            print(f'{name}: {original}')
        import ale_verify
        spec = importlib.util.spec_from_file_location('openroad_real_verify', MIGRATED / 'verify/verify.py')
        real_ale = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(real_ale)
        real_ale.OUTPUT, real_ale.REFERENCE, real_ale.SCORER = output, reference, scorer
        for name, stdout, expected in cases:
            if expected[0] != 'score':
                continue
            def fake_run(argv, **kwargs):
                return types.SimpleNamespace(returncode=0, stdout=stdout, stderr='')
            verification_path, verdict_path = root / 'verification.json', root / 'verdict.json'
            with patch.object(real_ale.subprocess, 'run', fake_run), patch.dict(os.environ, {
                'ALE_VERIFICATION_PATH': str(verification_path), 'ALE_VERDICT_PATH': str(verdict_path)}):
                real_ale.main()
            score = json.loads(verdict_path.read_text())['rewards']['overall']
            record = json.loads(verification_path.read_text())
            assert score == expected[1], (name, score, expected)
            assert record
            print(f'{name}: actual ALE record and verdict written, score={score}')


if __name__ == '__main__':
    main()
