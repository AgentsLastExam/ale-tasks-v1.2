"""Compare the frozen PCAP evaluator and ALE adapter on synthetic files.

Set ALE_V11_SOURCE_REPO and ALE_V11_ENGINE_REPO. No Windows VM or artifact
transport is exercised; the session implements the released UTF-8 text read.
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
source = source_repo / 'tasks/computing_math/pcap_enterprise_triage_01/main.py'
verify_dir = repo / 'tasks/computing_math/pcap_enterprise_triage_01/verify'
expected = json.loads((repo / 'migration/v1.1/inventory.json').read_text())['source_commit']
actual = subprocess.check_output(['git', '-C', str(source_repo), 'rev-parse', 'HEAD'], text=True).strip()
assert actual == expected
source_main = subprocess.check_output(['git', '-C', str(source_repo), 'show', f'{expected}:tasks/computing_math/pcap_enterprise_triage_01/main.py'])
sys.path[:0] = [str(engine / 'packages/ale-verify/src'), str(verify_dir)]
spec = importlib.util.spec_from_file_location('pcap_verify', verify_dir / 'verify.py')
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)

tree = ast.parse(source_main)
evaluate = next(node for node in tree.body if isinstance(node, ast.AsyncFunctionDef) and node.name == 'evaluate')
evaluate.decorator_list = []
module = ast.Module(body=[ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0), evaluate], type_ignores=[])
logger = logging.getLogger('pcap-parity')
logger.disabled = True
original = dict(vars(__import__('score')), logger=logger, os=os)
exec(compile(ast.fix_missing_locations(module), str(source), 'exec'), original)  # noqa: S102


class Session:
    async def read_file(self, path):
        return Path(path).read_text(encoding='utf-8')

    async def write_file(self, path, content):
        pass


async def main():
    with tempfile.TemporaryDirectory(prefix='pcap-parity-') as temp:
        root = Path(temp)
        (root / 'input').mkdir()
        (root / 'output').mkdir()
        output = root / 'output/report.json'
        schema = root / 'input/output_schema.json'
        reference = root / 'reference.json'
        cfg = SimpleNamespace(metadata={'output_path': str(output), 'schema_path': str(schema),
                                        'runtime_output_dir': str(root / 'output'), 'reference_path': str(reference)})
        verify.ROOT = root
        verify.REFERENCE = reference
        example = {'malware_family': 'x', 'compromised_host': 'x', 'initial_vector': {},
                   'c2_servers': [], 'infection_chain': [], 'exfiltration': {}, 'iocs': {}}
        cases = [
            ('valid', json.dumps(example), '{"type":"object"}', json.dumps(example), 1.0),
            ('mismatch', json.dumps({**example, 'malware_family': 'wrong'}), '{"type":"object"}', json.dumps(example), 0.85),
            ('missing output', None, '{"type":"object"}', json.dumps(example), 0.0),
            ('malformed output', '{', '{"type":"object"}', json.dumps(example), 0.0),
            ('missing schema', json.dumps(example), None, json.dumps(example), 0.0),
            ('invalid schema', json.dumps(example), '{', json.dumps(example), 0.0),
            ('missing reference', json.dumps(example), '{"type":"object"}', None, 0.0),
            ('invalid reference', json.dumps(example), '{"type":"object"}', '{', 0.0),
            ('missing keys', '{}', '{"type":"object"}', json.dumps(example), 0.0),
            ('schema gate', json.dumps(example), '{"type":"array"}', json.dumps(example), 0.0),
            ('BOM', '\ufeff' + json.dumps(example), '{"type":"object"}', json.dumps(example), 0.0),
        ]
        for name, output_text, schema_text, reference_text, expected_score in cases:
            for path, content in ((output, output_text), (schema, schema_text), (reference, reference_text)):
                path.unlink(missing_ok=True)
                if content is not None:
                    path.write_text(content, encoding='utf-8')
            old = (await original['evaluate'](cfg, Session()))[0]
            new = verify.evaluate()['score']
            assert abs(old - expected_score) < 1e-9 and abs(new - old) < 1e-9, (name, old, new)
            print(f'{name}: {new}')


asyncio.run(main())
