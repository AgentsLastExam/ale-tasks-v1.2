"""Compare frozen Ketcher and ALE entrypoints with a mocked chemistry subprocess.

Set ALE_V11_SOURCE_REPO to the frozen source Git repository. This checks
reference-before-output ordering and scorer invocation, not the Windows VM.
"""
from __future__ import annotations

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
from types import SimpleNamespace
import unittest
from unittest.mock import patch

SOURCE = os.environ.get('ALE_V11_SOURCE_REPO')
COMMIT = 'c53bb8d57a8cb456db207377a9901bcefb364ec1'
VERIFY = Path(__file__).resolve().parents[1]


@unittest.skipUnless(SOURCE, 'set ALE_V11_SOURCE_REPO')
class KetcherParity(unittest.TestCase):
    def test_entrypoint_and_reference_priority(self):
        def show(path):
            return subprocess.check_output(['git', '-C', SOURCE, 'show', f'{COMMIT}:{path}'])
        base = 'tasks/physical_sciences/ketcher_smiles_reproduction/'
        self.assertEqual(show(base + 'scripts/verify_smiles.py'), (VERIFY / 'verify_smiles.py').read_bytes())
        tree = ast.parse(show(base + 'main.py'))
        node = next(n for n in tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == 'evaluate')
        node.decorator_list = []
        tree = ast.fix_missing_locations(ast.Module(body=[ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0), node], type_ignores=[]))
        logger = logging.getLogger('ketcher_probe')
        logger.disabled = True
        async def missing(session, path, **kwargs):
            return not (await session.file_exists(path) or await session.directory_exists(path))
        namespace = {'logger': logger, 'json': json, 'EVAL_TMP_DIR': 'eval',
                     '_read_script': lambda _: '', '_log_missing_path': missing}
        exec(compile(tree, 'frozen_ketcher', 'exec'), namespace)  # noqa: S102
        with patch.dict(sys.modules, {'ale_verify': SimpleNamespace(CheckResult=object, Verification=object)}):
            spec = importlib.util.spec_from_file_location('ketcher_verify', VERIFY / 'verify.py')
            verifier = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(verifier)
        for label, ref_exists, out_exists, code, stdout, score, called in (
            ('both missing', False, False, 0, '', 0., False),
            ('missing reference', False, True, 0, '', 0., False),
            ('missing output', True, False, 0, '', 0., False),
            ('valid json', True, True, 0, '{"score":1}', 1., True),
            ('valid json nonzero', True, True, 1, '{"score":0.5}', .5, True),
            ('bad json', True, True, 0, '{', 0., True),
            ('empty nonzero', True, True, 1, '', 0., True),
        ):
            with self.subTest(label=label), tempfile.TemporaryDirectory() as directory:
                reference, output = Path(directory) / 'reference', Path(directory) / 'output'
                if ref_exists: reference.touch()
                if out_exists: output.touch()
                verifier.REFERENCE, verifier.OUTPUT = reference, output
                class Session:
                    interface = None
                    def __init__(self): self.interface = self
                    async def file_exists(self, path): return path == 'python' or Path(path).is_file()
                    async def directory_exists(self, path): return Path(path).is_dir()
                    async def create_dir(self, path): pass
                    async def write_file(self, path, contents): pass
                async def run(*args, **kwargs): return {'return_code': code, 'stdout': stdout, 'stderr': ''}
                namespace['_run_command'] = run
                meta = {'variant_name': '7yy', 'output_file': str(output), 'reference_file': str(reference),
                        'evaluator_python': 'python', 'similarity_threshold': .95}
                expected = asyncio.run(namespace['evaluate'](SimpleNamespace(metadata=meta), Session()))[0]
                result = SimpleNamespace(returncode=code, stdout=stdout, stderr='')
                with patch.object(verifier.subprocess, 'run', return_value=result) as invoked:
                    actual = float(verifier.evaluate().get('score', 0.))
                self.assertEqual((expected, actual, invoked.called), (score, score, called))
                print(label, actual)


if __name__ == '__main__':
    unittest.main()
