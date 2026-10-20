#!/usr/bin/env python3
"""Compare QM9 verifier output handling with the frozen v1.1 evaluator."""
import ast
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import types
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[3]
SOURCE = Path(os.environ['ALE_V11_SOURCE_REPO'])
REVISION = 'c53bb8d57a8cb456db207377a9901bcefb364ec1'
TASK = 'tasks/physical_sciences/qm9_mmff94_forcefield_survey_1'


def main():
    original = subprocess.check_output(
        ['git', '-C', str(SOURCE), 'show', f'{REVISION}:{TASK}/main.py'], text=True
    )
    function = next(node for node in ast.parse(original).body
                    if isinstance(node, ast.FunctionDef) and node.name == '_extract_json_payload')
    function.returns = None
    for arg in function.args.args:
        arg.annotation = None
    namespace = {'json': json}
    exec(compile(ast.Module(body=[function], type_ignores=[]), '<frozen-qm9>', 'exec'), namespace)
    extract_original = namespace['_extract_json_payload']

    checks = []
    class Verification:
        def check(self, name, result): checks.append(result)
        def aggregate(self, *args, **kwargs): pass
        def write(self): pass
    class CheckResult:
        def __init__(self, score, raw_value): self.score, self.raw_value = score, raw_value

    spec = importlib.util.spec_from_file_location('qm9_wrapper', REPO / TASK / 'verify/verify.py')
    wrapper = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {'ale_verify': types.SimpleNamespace(
            Verification=Verification, CheckResult=CheckResult)}):
        spec.loader.exec_module(wrapper)

    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        wrapper.REFERENCE = root / 'reference'
        wrapper.OUTPUT = root / 'output'
        wrapper.REFERENCE.mkdir()
        wrapper.OUTPUT.mkdir()
        for stdout in (
            '{"score": 0.5}',
            'diagnostic line\n{"score": 0.75}\n',
            '{"score": 0.1}\nnot json\n{"score": 1.0}\ntrailing diagnostic',
            'noise\n{"phase_fracs": {}}\n',
        ):
            expected = extract_original(stdout)
            completed = subprocess.CompletedProcess([], 0, stdout, '')
            with patch.object(wrapper.subprocess, 'run', return_value=completed):
                checks.clear()
                wrapper.main()
            assert checks[0].score == float(expected.get('score', 0.0))
            assert checks[0].raw_value == expected

        for stdout in ('', 'no JSON\n', '{"error": "missing reference"}'):
            completed = subprocess.CompletedProcess([], 0, stdout, '')
            with patch.object(wrapper.subprocess, 'run', return_value=completed):
                try:
                    wrapper.main()
                except RuntimeError:
                    pass
                else:
                    raise AssertionError(f'Invalid evaluator output accepted: {stdout!r}')
        wrapper.OUTPUT.rmdir()
        checks.clear()
        wrapper.main()
        assert checks[0].score == 0.0
    print('PASS: frozen QM9 JSON extraction, missing-score default, and missing-output score')


if __name__ == '__main__':
    main()
