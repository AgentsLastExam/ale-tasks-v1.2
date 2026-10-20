"""Compare frozen ECG superclass evaluation and ALE on small synthetic CSVs.

Set ALE_V11_SOURCE_REPO and ALE_V11_ENGINE_REPO. No VM or transport is used.
"""

import ast
import asyncio
import importlib.util
import json
import logging
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

repo = Path(__file__).resolve().parents[3]
source_repo = Path(os.environ['ALE_V11_SOURCE_REPO']).resolve(strict=True)
engine = Path(os.environ['ALE_V11_ENGINE_REPO']).resolve(strict=True)
task_id = os.environ.get('ALE_ECG_TASK', 'ecg_superclass_ptbxl')
if task_id not in {'ecg_superclass_ptbxl', 'ecg_rhythm_conduction_ptbxl'}:
    raise ValueError('Unsupported ECG task')
source_dir = source_repo / 'tasks/health_medicine' / task_id
verify_dir = repo / 'tasks/health_medicine' / task_id / 'verify'
expected = json.loads((repo / 'migration/v1.1/inventory.json').read_text())['source_commit']
actual = subprocess.check_output(['git', '-C', str(source_repo), 'rev-parse', 'HEAD'], text=True).strip()
assert actual == expected
source_task = f'tasks/health_medicine/{task_id}'
source_scorer = subprocess.check_output(['git', '-C', str(source_repo), 'show', f'{expected}:{source_task}/scripts/score_predictions.py'])
source_main = subprocess.check_output(['git', '-C', str(source_repo), 'show', f'{expected}:{source_task}/main.py'])
assert source_scorer == (verify_dir / 'score_predictions.py').read_bytes()
sys.path[:0] = [str(engine / 'packages/ale-verify/src'), str(verify_dir)]
from score_predictions import score_prediction_tables

spec = importlib.util.spec_from_file_location('ecg_verify', verify_dir / 'verify.py')
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)
tree = ast.parse(source_main)
evaluate = next(node for node in tree.body if isinstance(node, ast.AsyncFunctionDef) and node.name == 'evaluate')
evaluate.decorator_list = []
module = ast.Module(body=[ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0), evaluate], type_ignores=[])
logger = logging.getLogger('ecg-parity')
logger.disabled = True
original = {'logger': logger, 'json': json, 'score_prediction_tables': score_prediction_tables,
            'EXPECTED_LABELS': verify.LABELS, '_log_score': lambda *args: None}
exec(compile(ast.fix_missing_locations(module), str(source_dir / 'main.py'), 'exec'), original)  # noqa: S102


class Session:
    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()

    async def read_file(self, path):
        return Path(path).read_text(encoding='utf-8')


async def main():
    with tempfile.TemporaryDirectory(prefix='ecg-parity-') as temp:
        root = Path(temp)
        output, reference = root / 'output.csv', root / 'reference.csv'
        cfg = SimpleNamespace(metadata={'output_file': str(output), 'reference_file': str(reference),
                                        'variant_name': task_id, 'score_threshold': verify.THRESHOLD})
        verify.OUTPUT, verify.REFERENCE = output, reference
        old_env = {name: os.environ.get(name) for name in ('ALE_VERIFICATION_PATH', 'ALE_VERDICT_PATH')}
        try:
            os.environ['ALE_VERIFICATION_PATH'] = str(root / 'verification.json')
            os.environ['ALE_VERDICT_PATH'] = str(root / 'rewards.json')
            truth = (','.join(['ecg_id', *verify.LABELS]) + '\n1,' +
                     ','.join(['1'] * len(verify.LABELS)) + '\n').encode()
            invalid_header = truth.replace(b'ecg_id,', b'id,', 1)
            cases = [
                ('exact', truth, truth, 1.0),
                ('invalid header', invalid_header, truth, 0.0),
                ('missing output', None, truth, 0.0),
                ('missing reference', truth, None, 0.0),
                ('invalid output UTF-8', b'\xff', truth, 0.0),
                ('invalid reference UTF-8', truth, b'\xff', 0.0),
                ('invalid reference header', truth, b'invalid\n', 0.0),
            ]
            for name, candidate, target, expected_score in cases:
                for path, content in ((output, candidate), (reference, target)):
                    path.unlink(missing_ok=True)
                    if content is not None:
                        path.write_bytes(content)
                old = (await original['evaluate'](cfg, Session()))[0]
                verify.main()
                new = json.loads((root / 'rewards.json').read_text())['rewards']['overall']
                assert old == new == expected_score, (name, old, new)
                print(f'{name}: {new}')
        finally:
            for name, value in old_env.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value


asyncio.run(main())
