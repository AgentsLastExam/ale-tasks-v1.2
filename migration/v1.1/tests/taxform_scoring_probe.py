"""Compare frozen tax-form evaluator and ALE with synthetic local JSON files.

Set ALE_V11_SOURCE_REPO and ALE_V11_ENGINE_REPO; no Windows VM is used.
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
source = Path(os.environ['ALE_V11_SOURCE_REPO']).resolve(strict=True)
engine = Path(os.environ['ALE_V11_ENGINE_REPO']).resolve(strict=True)
task = 'tasks/business_finance/taxform_4_1'
verify_dir = repo / task / 'verify'
commit = json.loads((repo / 'migration/v1.1/inventory.json').read_text())['source_commit']
source_main = subprocess.check_output(['git', '-C', str(source), 'show', f'{commit}:{task}/main.py'])
source_scorer = subprocess.check_output(['git', '-C', str(source), 'show', f'{commit}:{task}/scripts/score_taxform_outputs.py'])
assert source_scorer == (verify_dir / 'score_taxform_outputs.py').read_bytes()
sys.path[:0] = [str(engine / 'packages/ale-verify/src'), str(verify_dir)]
from score_taxform_outputs import score_variant_outputs

spec = importlib.util.spec_from_file_location('taxform_verify', verify_dir / 'verify.py')
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)
tree = ast.parse(source_main)
evaluate = next(n for n in tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == 'evaluate')
evaluate.decorator_list = []
module = ast.Module(body=[ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0), evaluate], type_ignores=[])
logger = logging.getLogger('taxform-parity')
logger.disabled = True


async def read_json_remote(session, path):
    return json.loads(await session.read_file(path))


original = {'logger': logger, 'json': json, 'score_variant_outputs': score_variant_outputs,
            '_read_json_remote': read_json_remote, 'win_join': lambda a, b: str(Path(a) / b)}
exec(compile(ast.fix_missing_locations(module), f'{commit}:{task}/main.py', 'exec'), original)  # noqa: S102


class Session:
    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()

    async def read_file(self, path):
        return Path(path).read_text(encoding='utf-8')


async def main():
    with tempfile.TemporaryDirectory(prefix='taxform-parity-') as temp:
        root = Path(temp)
        output, reference = root / 'output', root / 'reference'
        output.mkdir()
        reference.mkdir()
        ref, alt, out = reference / 'form1040_gt.json', reference / 'form1040_gt_alt.json', output / 'form1040_output.json'
        cfg = SimpleNamespace(metadata={'remote_output_dir': str(output), 'reference_dir': str(reference),
                                        'output_forms': ['form1040'], 'variant_name': 'variant_1'})
        verify.OUTPUT, verify.REFERENCE = out, reference
        old_env = {name: os.environ.get(name) for name in ('ALE_VERIFICATION_PATH', 'ALE_VERDICT_PATH')}
        try:
            os.environ['ALE_VERIFICATION_PATH'] = str(root / 'verification.json')
            os.environ['ALE_VERDICT_PATH'] = str(root / 'rewards.json')
            sample = {'fields': {'line_1': {'type': 'text', 'value': '12'}}}
            valid = json.dumps(sample)
            cases = [
                ('valid', valid, None, valid, ('score', 1.0)),
                ('missing output', valid, None, None, ('score', 0.0)),
                ('missing reference', None, None, valid, ('score', 0.0)),
                ('invalid JSON', valid, None, '{', ('score', 0.0)),
                ('alternate is directory', valid, 'directory', valid, ('score', 0.0)),
                ('non-object output', valid, None, 'null', ('error', 'TypeError')),
                ('non-object reference', '[]', None, valid, ('error', 'AttributeError')),
            ]
            for name, ref_data, alt_data, out_data, expected in cases:
                for path, content in ((ref, ref_data), (alt, alt_data), (out, out_data)):
                    if path.is_dir():
                        path.rmdir()
                    else:
                        path.unlink(missing_ok=True)
                    if content == 'directory':
                        path.mkdir()
                    elif content is not None:
                        path.write_text(content, encoding='utf-8')
                try:
                    old = ('score', (await original['evaluate'](cfg, Session()))[0])
                except Exception as error:
                    old = ('error', type(error).__name__)
                try:
                    verify.main()
                    new = ('score', json.loads((root / 'rewards.json').read_text())['rewards']['overall'])
                except Exception as error:
                    new = ('error', type(error).__name__)
                assert old == new == expected, (name, old, new)
                print(f'{name}: {new}')
        finally:
            for name, value in old_env.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value


asyncio.run(main())
