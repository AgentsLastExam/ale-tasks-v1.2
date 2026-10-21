"""Compare the frozen and ALE workbook scorers with local file operations.

Set ALE_V11_SOURCE_REPO, ALE_EQUITY_REFERENCE and ALE_EQUITY_WORKBOOK.
Requires the openpyxl runtime; no Windows or Office execution is performed.
"""
from __future__ import annotations

import ast
import asyncio
from dataclasses import asdict
import hashlib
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
REFERENCE = os.environ.get('ALE_EQUITY_REFERENCE')
WORKBOOK = os.environ.get('ALE_EQUITY_WORKBOOK')
COMMIT = 'c53bb8d57a8cb456db207377a9901bcefb364ec1'
VERIFY = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@unittest.skipUnless(SOURCE and REFERENCE and WORKBOOK, 'set source and verified reference/workbook paths')
class EquityParity(unittest.TestCase):
    def test_original_and_ale_scores(self):
        def show(path):
            return subprocess.check_output(['git', '-C', SOURCE, 'show', f'{COMMIT}:{path}'])
        base = 'tasks/business_finance/equity_research_summary/'
        self.assertEqual(show(base + 'scripts/score_workbook.py'), (VERIFY / 'score_workbook.py').read_bytes())
        manifest_data, workbook_data = Path(REFERENCE).read_bytes(), Path(WORKBOOK).read_bytes()
        self.assertEqual(hashlib.sha256(manifest_data).hexdigest(), '5fc1ce9004a046f7c9277975c36a7d05f9c4be06b027fc080665854a8a388cd7')
        self.assertEqual(hashlib.sha256(workbook_data).hexdigest(), 'e9ad5a84a387cbb326101414bccf774ae5a212bf16c9fbccec846ef23b82b95a')
        scorer = load('score_workbook', VERIFY / 'score_workbook.py')
        with patch.dict(sys.modules, {'ale_verify': SimpleNamespace(CheckResult=object, Verification=object)}):
            verifier = load('equity_verify', VERIFY / 'verify.py')
        tree = ast.parse(show(base + 'main.py'))
        node = next(n for n in tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == 'evaluate')
        node.decorator_list = []
        module = ast.fix_missing_locations(ast.Module(body=[ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0), node], type_ignores=[]))
        logger = logging.getLogger('equity_probe')
        logger.disabled = True
        namespace = {'logger': logger, 'json': json, 'score_workbook_bytes': scorer.score_workbook_bytes, '_log_result': lambda *args: None}
        exec(compile(module, 'frozen_equity', 'exec'), namespace)  # noqa: S102
        class Session:
            async def file_exists(self, path): return Path(path).is_file()
            async def directory_exists(self, path): return Path(path).is_dir()
            async def read_bytes(self, path): return Path(path).read_bytes()
            async def read_file(self, path): return Path(path).read_text(encoding='utf-8')
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output, reference = root / 'workbook.xlsx', root / 'reference.json'
            verifier.OUTPUT, verifier.REFERENCE = output, reference
            metadata = {'output_workbook': str(output), 'reference_manifest': str(reference), 'variant_name': 'tsla_fy2023'}
            for case in ('real reference', 'missing output', 'missing reference', 'invalid manifest', 'invalid workbook', 'unreadable output'):
                with self.subTest(case=case):
                    output.write_bytes(workbook_data)
                    reference.write_bytes(manifest_data)
                    if case == 'missing output': output.unlink()
                    if case == 'missing reference': reference.unlink()
                    if case == 'invalid manifest': reference.write_text('{')
                    if case == 'invalid workbook': output.write_bytes(b'not a workbook')
                    if case == 'unreadable output': output.unlink(); output.mkdir()
                    expected = asyncio.run(namespace['evaluate'](SimpleNamespace(metadata=metadata), Session()))[0]
                    actual = verifier.evaluate()['score']
                    self.assertEqual(expected, actual)
                    print(case, actual)
                    if case == 'unreadable output': output.rmdir()


if __name__ == '__main__':
    unittest.main()
