"""Compare the v1.1 and ALE score wrappers; source is read at the frozen commit."""
import ast
import asyncio
import importlib.util
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

VERIFY = Path(__file__).resolve().parents[1]
COMMIT = 'c53bb8d57a8cb456db207377a9901bcefb364ec1'
SOURCE = os.environ.get('ALE_V11_SOURCE_REPO')


def load_verifier():
    spec = importlib.util.spec_from_file_location('egt710_verifier', VERIFY / 'verify.py')
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {'ale_verify': types.SimpleNamespace(CheckResult=object, Verification=object)}):
        spec.loader.exec_module(module)
    return module


@unittest.skipUnless(SOURCE, 'set ALE_V11_SOURCE_REPO to the frozen source repository')
class ScoreParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        def show(path):
            return subprocess.check_output(['git', '-C', SOURCE, 'show', f'{COMMIT}:{path}'])

        base = 'tasks/physical_sciences/egt710_table1_smiles_extraction/'
        assert show(base + 'scripts/verify_submission.py') == (VERIFY / 'verify_submission.py').read_bytes()
        tree = ast.parse(show(base + 'main.py'))
        node = next(n for n in tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == 'evaluate')
        node.decorator_list = []
        module = ast.fix_missing_locations(ast.Module(body=[
            ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0), node,
        ], type_ignores=[]))
        logger = logging.getLogger('egt710_probe')
        logger.disabled = True
        async def log_missing(session, path, **kwargs):
            return not (await session.file_exists(path) or await session.directory_exists(path))
        cls.ns = {'json': json, 'logger': logger, 'EVAL_TMP_DIR': 'eval', '_read_script': lambda _: 'script', '_log_missing_path': log_missing}
        exec(compile(module, 'frozen_egt710', 'exec'), cls.ns)  # noqa: S102

    def test_frozen_and_ale_entrypoints(self):
        cases = (
            ('absent output', False, True, 0, '', 0.0),
            ('absent reference', True, False, 0, '', 0.0),
            ('invalid json', True, True, 0, '{', 0.0),
            ('empty output', True, True, 1, '', 0.0),
            ('valid score', True, True, 0, '{"score":0.75}', 0.75),
            ('nonzero with valid json', True, True, 1, '{"score":0.5}', 0.5),
            ('missing score', True, True, 0, '{}', 0.0),
            ('unexpected-error payload', True, True, 0, '{"score":0,"reason":"unexpected_error:test"}', 0.0),
        )
        for label, output_exists, ref_exists, code, stdout, score in cases:
            with self.subTest(label=label), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                output, ref = root / 'output', root / 'reference'
                if output_exists:
                    output.touch()
                if ref_exists:
                    ref.touch()
                meta = {'variant_name': 'table2', 'output_file': str(output),
                        'reference_file': str(ref), 'evaluator_python': 'python'}
                class Session:
                    interface = None
                    def __init__(self):
                        self.interface = self
                    async def create_dir(self, path):
                        pass
                    async def write_file(self, path, contents):
                        pass
                    async def file_exists(self, path):
                        return path == 'python' or Path(path).is_file()
                    async def directory_exists(self, path):
                        return Path(path).is_dir()
                async def run(*args, **kwargs):
                    return {'return_code': code, 'stdout': stdout, 'stderr': ''}
                self.ns['_run_command'] = run
                original = asyncio.run(self.ns['evaluate'](types.SimpleNamespace(metadata=meta), Session()))[0]
                verifier = load_verifier()
                verifier.OUTPUT, verifier.REFERENCE = output, ref
                with patch.object(verifier.subprocess, 'run', return_value=types.SimpleNamespace(returncode=code, stdout=stdout, stderr='')):
                    migrated = verifier.evaluate()['score']
                self.assertEqual((original, migrated), (score, score))


if __name__ == '__main__':
    unittest.main()
