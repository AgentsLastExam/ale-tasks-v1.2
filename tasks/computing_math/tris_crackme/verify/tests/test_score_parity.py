"""Compare the frozen registry scorer with the ALE verifier using a registry stub."""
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
from types import SimpleNamespace
import unittest
from unittest.mock import patch

SOURCE = os.environ.get('ALE_V11_SOURCE_REPO')
COMMIT = 'c53bb8d57a8cb456db207377a9901bcefb364ec1'
VERIFY = Path(__file__).resolve().parents[1] / 'verify.py'


class CheckResult:
    def __init__(self, value):
        self.value = value


class Verification:
    last = None
    def check(self, name, result):
        self.value = result.value
    def aggregate(self, *args, **kwargs):
        pass
    def write(self):
        Verification.last = self.value


@unittest.skipUnless(SOURCE, 'set ALE_V11_SOURCE_REPO')
class RegistryParity(unittest.TestCase):
    def test_frozen_and_ale_entrypoints(self):
        source = subprocess.check_output(['git', '-C', SOURCE, 'show',
            f'{COMMIT}:tasks/computing_math/tris_crackme/main.py'])
        tree = ast.parse(source)
        names = {'generate_password', 'last_json', 'trim_text', 'evaluate'}
        definitions = [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names]
        for node in definitions:
            node.decorator_list = []
        module = ast.fix_missing_locations(ast.Module(body=[
            ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0), *definitions], type_ignores=[]))
        logger = logging.getLogger('registry_probe')
        logger.disabled = True
        ns = {'json': json, 'os': os, 'logger': logger}
        exec(compile(module, 'frozen_tris', 'exec'), ns)  # noqa: S102
        score_defs = {n.name: ast.dump(n, include_attributes=False) for n in ast.parse(VERIFY.read_bytes()).body if isinstance(n, ast.FunctionDef)}
        old_defs = {n.name: ast.dump(n, include_attributes=False) for n in definitions}
        self.assertEqual(score_defs['generate_password'], old_defs['generate_password'])
        for label, name, code, failure in [
            ('valid', 'tester', ns['generate_password']('tester'), None),
            ('wrong code', 'tester', 'wrong', None),
            ('empty name', '', '', None),
            ('numeric zero name', 0, 48, None),
            ('numeric valid code', 'A', 65, None),
            ('numeric invalid code', 0, 0, None),
            ('missing key', '', '', FileNotFoundError('missing')),
            ('denied', '', '', PermissionError('denied')),
            ('invalid query', '', '', RuntimeError('bad registry value')),
        ]:
            with self.subTest(label=label):
                class Session:
                    async def run_command(self, command, check=False):
                        if failure:
                            raise failure
                        # Get-ItemProperty values are cast with PowerShell [string].
                        return {'stdout': json.dumps({'exists': True, 'RegName': str(name), 'RegCode': str(code)})}
                    async def write_file(self, *args):
                        pass
                meta = {'remote_output_dir': 'output', 'registry_path': 'registry'}
                original = asyncio.run(ns['evaluate'](SimpleNamespace(metadata=meta), Session()))[0]
                class Key:
                    def __enter__(self): return self
                    def __exit__(self, *args): pass
                def open_key(*args):
                    if failure: raise failure
                    return Key()
                def query(key, field):
                    return (name if field == 'RegName' else code, 1)
                winreg = SimpleNamespace(HKEY_CURRENT_USER=1, OpenKey=open_key, QueryValueEx=query)
                with patch.dict(sys.modules, {'winreg': winreg, 'ale_verify': SimpleNamespace(CheckResult=CheckResult, Verification=Verification)}):
                    spec = importlib.util.spec_from_file_location('tris_verifier', VERIFY)
                    verifier = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(verifier)
                    verifier.main()
                self.assertEqual(Verification.last, original)
                print(label, original)


if __name__ == '__main__':
    unittest.main()
