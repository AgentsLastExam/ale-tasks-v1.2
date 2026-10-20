"""Compare frozen Metabase scoring and ALE for local UTF-8 input cases.

Set ALE_V11_SOURCE_REPO and ALE_V11_ENGINE_REPO. Uses a local session, not
Windows, the Metabase UI, artifact transport or the release's private data.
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
source_dir = source_repo / 'tasks/business_finance/metabase_bi_dashboard_01'
verify_dir = repo / 'tasks/business_finance/metabase_bi_dashboard_01/verify'
expected = json.loads((repo / 'migration/v1.1/inventory.json').read_text())['source_commit']
actual = subprocess.check_output(['git', '-C', str(source_repo), 'rev-parse', 'HEAD'], text=True).strip()
assert actual == expected
source_task = 'tasks/business_finance/metabase_bi_dashboard_01'
source_main = subprocess.check_output(['git', '-C', str(source_repo), 'show', f'{expected}:{source_task}/main.py'])
source_scorer = subprocess.check_output(['git', '-C', str(source_repo), 'show', f'{expected}:{source_task}/scripts/evaluate_metrics.py'])
assert source_scorer == (verify_dir / 'evaluate_metrics.py').read_bytes()
sys.path[:0] = [str(engine / 'packages/ale-verify/src'), str(verify_dir)]
from evaluate_metrics import score_metrics

spec = importlib.util.spec_from_file_location('metabase_verify', verify_dir / 'verify.py')
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)
tree = ast.parse(source_main)
evaluate = next(node for node in tree.body if isinstance(node, ast.AsyncFunctionDef) and node.name == 'evaluate')
evaluate.decorator_list = []
module = ast.Module(body=[ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0), evaluate], type_ignores=[])
logger = logging.getLogger('metabase-parity')
logger.disabled = True
original = {'logger': logger, 'score_metrics': score_metrics}
exec(compile(ast.fix_missing_locations(module), str(source_dir / 'main.py'), 'exec'), original)  # noqa: S102


class Session:
    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()

    async def read_file(self, path):
        return Path(path).read_text(encoding='utf-8')


async def main():
    with tempfile.TemporaryDirectory(prefix='metabase-parity-') as temp:
        root = Path(temp)
        output, reference = root / 'output.json', root / 'reference.json'
        cfg = SimpleNamespace(metadata={'output_file': str(output), 'reference_file': str(reference)})
        verify.OUTPUT, verify.REFERENCE = output, reference
        old_env = {name: os.environ.get(name) for name in ('ALE_VERIFICATION_PATH', 'ALE_VERDICT_PATH')}
        try:
            os.environ['ALE_VERIFICATION_PATH'] = str(root / 'verification.json')
            os.environ['ALE_VERDICT_PATH'] = str(root / 'rewards.json')
            data = {'total_revenue': 100, 'total_completed_orders': 10, 'average_order_value': 10,
                    'revenue_by_category': {}, 'monthly_revenue': {}, 'top_10_customers': [],
                    'orders_by_device': {}, 'orders_by_channel': {}, 'event_funnel': {},
                    'conversion_rate': 0.1, 'unique_purchasing_customers': 10}
            valid = json.dumps(data).encode('utf-8')
            partial = json.dumps({**data, 'total_revenue': 0}).encode('utf-8')
            cases = [
                ('valid', valid, valid, 1.0),
                ('incorrect revenue', partial, valid, 0.9091),
                ('missing output', None, b'{}', 0.0),
                ('missing reference', b'{}', None, 0.0),
                ('invalid output UTF-8', b'\xff', b'{}', 0.0),
                ('invalid reference UTF-8', b'{}', b'\xff', 0.0),
                ('invalid output JSON', b'{', b'{}', 0.0),
                ('invalid reference JSON', b'{}', b'{', 0.0),
                ('empty objects', b'{}', b'{}', 0.0),
            ]
            for name, candidate, truth, expected_score in cases:
                for path, content in ((output, candidate), (reference, truth)):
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
