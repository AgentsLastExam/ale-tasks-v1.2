"""Offline regression for the frozen PCB scoring entrypoint.

Set ALE_V11_SOURCE_REPO and ALE_PCB_GOLD to the frozen Git repository and an
independently verified gold PCB. KiCad DRC and the session are substituted.
"""
from __future__ import annotations

import ast
import asyncio
import importlib.util
import hashlib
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

VERIFY = Path(__file__).resolve().parents[1]
SOURCE = os.environ.get('ALE_V11_SOURCE_REPO')
GOLD = os.environ.get('ALE_PCB_GOLD')
COMMIT = 'c53bb8d57a8cb456db207377a9901bcefb364ec1'


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class CaptureVerification:
    value = None
    def check(self, name, result):
        self.value = result.value
    def aggregate(self, *args, **kwargs):
        pass
    def write(self):
        CaptureVerification.value = self.value


class CheckResult:
    def __init__(self, value, **kwargs):
        self.value = value


@unittest.skipUnless(SOURCE and GOLD, 'set ALE_V11_SOURCE_REPO and ALE_PCB_GOLD')
class PcbScoreParity(unittest.TestCase):
    def test_original_and_migrated_with_drc_controls(self):
        def show(path):
            return subprocess.check_output(['git', '-C', SOURCE, 'show', f'{COMMIT}:{path}'])
        base = 'tasks/engineering/pcb_layout_kicad_1/'
        self.assertEqual(show(base + 'scripts/score_outputs.py'), (VERIFY / 'score_outputs.py').read_bytes())
        tree = ast.parse(show(base + 'main.py'))
        node = next(n for n in tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == 'evaluate')
        node.decorator_list = []
        parsed = ast.fix_missing_locations(ast.Module(body=[
            ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0), node,
        ], type_ignores=[]))
        scorer = load('score_outputs', VERIFY / 'score_outputs.py')
        with patch.dict(sys.modules, {'score_outputs': scorer, 'ale_verify': SimpleNamespace(CheckResult=CheckResult, Verification=CaptureVerification)}):
            verifier = load('pcb_verify', VERIFY / 'verify.py')
        logger = logging.getLogger('pcb_probe')
        logger.disabled = True
        namespace = dict(logger=logger, json=json, tempfile=tempfile, TASK_NAME='pcb',
                         ADMIN_FIXTURE_OUTPUT_DIRS={'output_test_pos', 'output_test_neg'},
                         score_from_text=scorer.score_from_text)
        exec(compile(parsed, 'frozen_pcb', 'exec'), namespace)  # noqa: S102
        original = namespace['evaluate']
        data = Path(GOLD).read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(), 'd5ee18af82ab53d6df808bfdf23fcf13f420a2b711347b8d416289436d22d70c')
        for label in ('pass', 'drc failure', 'second read failure', 'structural failure', 'missing'):
            with self.subTest(label=label), tempfile.TemporaryDirectory() as directory:
                output = Path(directory)
                pcb = output / 'mini_encabulator.kicad_pcb'
                if label != 'missing':
                    pcb.write_bytes(b'(kicad_pcb)' if label == 'structural failure' else data)
                verifier.OUTPUT = output
                async def find(meta, session):
                    return str(pcb) if pcb.exists() else None
                async def drc(meta, path, session):
                    if label == 'second read failure':
                        return None, 'copy failed'
                    return json.dumps({'violations': [{}] if label == 'drc failure' else [], 'unconnected_items': []}), None
                namespace['_find_output_pcb'], namespace['_run_kicad_drc'] = find, drc
                class Session:
                    async def read_bytes(self, path):
                        return Path(path).read_bytes()
                expected = asyncio.run(original(SimpleNamespace(metadata={'remote_output_dir': str(output), 'output_dir_name': 'output'}), Session()))[0]
                def fake_run(command, **kwargs):
                    report = Path(command[command.index('--output') + 1])
                    report.write_text(json.dumps({'violations': [{}] if label == 'drc failure' else [], 'unconnected_items': []}))
                    return SimpleNamespace(returncode=0, stderr='')
                read_bytes = Path.read_bytes
                reads = 0
                def read_once(path):
                    nonlocal reads
                    if path == pcb:
                        reads += 1
                        if label == 'second read failure' and reads == 2:
                            raise OSError('copy failed')
                    return read_bytes(path)
                with patch.object(verifier.subprocess, 'run', side_effect=fake_run), patch.object(Path, 'read_bytes', read_once):
                    verifier.main()
                self.assertEqual(CaptureVerification.value, expected)
                print(label, expected)


if __name__ == '__main__':
    unittest.main()
