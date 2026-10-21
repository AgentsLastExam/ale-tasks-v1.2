"""Compare frozen v1.1 evaluate with ALE using the locally staged reference archive.

Set V11_SOURCE_REPO to the git repository containing c53bb8. The staged archive
is test input; no VM, KiCad application, or network is used.
"""
import ast
import asyncio
import importlib.util
import json
import logging
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch
import zipfile

VERIFY_DIR = Path(__file__).resolve().parents[1]
COMMIT = 'c53bb8d57a8cb456db207377a9901bcefb364ec1'
SOURCE_ROOT = 'tasks/engineering/kicad_navswitch_library_integration_release_002'


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


scorer = load_module('navswitch_score_outputs', VERIFY_DIR / 'score_outputs.py')
with patch.dict(sys.modules, {'ale_verify': types.SimpleNamespace(CheckResult=object, Verification=object),
                              'score_outputs': scorer}):
    wrapper = load_module('navswitch_verify', VERIFY_DIR / 'verify.py')


def frozen_entrypoint():
    repo = os.environ.get('V11_SOURCE_REPO')
    if not repo:
        raise unittest.SkipTest('set V11_SOURCE_REPO to the frozen source git repository')
    def show(path):
        return subprocess.check_output(['git', '-C', repo, 'show', f'{COMMIT}:{path}'])
    assert show(SOURCE_ROOT + '/scripts/score_outputs.py') == (VERIFY_DIR / 'score_outputs.py').read_bytes()
    parsed = ast.parse(show(SOURCE_ROOT + '/main.py'))
    selected = [n for n in parsed.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                and n.name in {'_cmd_stdout', '_cmd_stderr', '_cmd_returncode', 'evaluate'}]
    for node in selected:
        node.decorator_list = []
    tree = ast.Module(body=[ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0),
                            *selected], type_ignores=[])
    module = types.ModuleType('frozen_navswitch')
    module.__dict__.update(json=json, logger=logging.getLogger('frozen_navswitch'),
                           EVAL_TMP_DIR='temporary', _read_script=lambda _: 'frozen script')
    exec(compile(ast.fix_missing_locations(tree), '<frozen v1.1>', 'exec'), module.__dict__)
    return module


class VerificationStub:
    current = None
    def __init__(self):
        VerificationStub.current = self
    def check(self, name, result):
        self.score = result.value
    def aggregate(self, *args, **kwargs):
        pass
    def write(self):
        pass


class CheckResultStub:
    def __init__(self, value, raw_value=None):
        self.value = value


class Session:
    def __init__(self, output, project, reference):
        self.interface = self
        self.paths = [output, project, reference]
    async def create_dir(self, path):
        pass
    async def write_file(self, path, data):
        pass
    async def run_command(self, command, *, check=True):
        process = subprocess.run([sys.executable, str(VERIFY_DIR / 'score_outputs.py'),
                                  '--agent-dir', str(self.paths[0]),
                                  '--reference-project-dir', str(self.paths[1]),
                                  '--reference-outputs-dir', str(self.paths[2])],
                                 capture_output=True, text=True)
        if check and process.returncode:
            raise RuntimeError('scorer subprocess failed')
        return {'stdout': process.stdout, 'stderr': process.stderr, 'return_code': process.returncode}


class ScoringParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = frozen_entrypoint()
        if not (VERIFY_DIR / 'assets/reference.zip').is_file():
            raise unittest.SkipTest('staged verify/assets/reference.zip is unavailable')

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.reference = root / 'reference'
        with zipfile.ZipFile(VERIFY_DIR / 'assets/reference.zip') as archive:
            archive.extractall(self.reference)
        self.output = root / 'output'
        shutil.copytree(self.reference / 'gold_project', self.output)
        shutil.copytree(self.reference / 'expected_outputs', self.output, dirs_exist_ok=True)
        self.archive = root / 'reference.zip'
        shutil.copyfile(VERIFY_DIR / 'assets/reference.zip', self.archive)
        self.session = Session(self.output, self.reference / 'gold_project', self.reference / 'expected_outputs')
        self.meta = dict(remote_output_dir='output', reference_project_dir='project', reference_outputs_dir='reference')
        for p in (patch.object(wrapper, 'OUTPUT', self.output), patch.object(wrapper, 'REFERENCE_ARCHIVE', self.archive),
                  patch.object(wrapper, 'Verification', VerificationStub), patch.object(wrapper, 'CheckResult', CheckResultStub)):
            p.start()
            self.addCleanup(p.stop)

    def compare(self):
        original = asyncio.run(self.original.evaluate(types.SimpleNamespace(metadata=self.meta), self.session))[0]
        wrapper.main()
        self.assertEqual(original, VerificationStub.current.score)
        return original

    def test_reference_output_and_missing_deliverable(self):
        self.assertEqual(self.compare(), 1.0)
        (self.output / 'project.net').unlink()
        self.assertEqual(self.compare(), 0.0)

    def test_missing_reference_archive_matches_missing_reference_directory(self):
        self.archive.unlink()
        shutil.rmtree(self.reference)
        self.assertEqual(self.compare(), 0.0)

    def test_missing_output(self):
        shutil.rmtree(self.output)
        self.assertEqual(self.compare(), 0.0)

    def test_score_exception_preserves_infrastructure_failure(self):
        (self.reference / 'expected_outputs' / 'project.net').unlink()
        with self.assertRaises(RuntimeError):
            asyncio.run(self.original.evaluate(types.SimpleNamespace(metadata=self.meta), self.session))
        # Rebuild the archive with the same missing reference used by the frozen entrypoint.
        with zipfile.ZipFile(self.archive, 'w') as archive:
            for path in self.reference.rglob('*'):
                if path.is_file():
                    archive.write(path, path.relative_to(self.reference))
        with self.assertRaises(FileNotFoundError):
            wrapper.main()

    def test_invalid_erc_parses_as_failed_weight(self):
        (self.output / 'erc.json').write_text('{ malformed', encoding='utf-8')
        self.assertEqual(self.compare(), 0.9)

    def test_corrupt_archive_remains_infrastructure_failure(self):
        self.archive.write_bytes(b'not a zip')
        with self.assertRaises(zipfile.BadZipFile):
            wrapper.main()

    def test_extraction_error_remains_infrastructure_failure(self):
        with patch.object(zipfile.ZipFile, 'extractall', side_effect=FileNotFoundError('output filesystem failed')):
            with self.assertRaisesRegex(FileNotFoundError, 'output filesystem failed'):
                wrapper.main()


if __name__ == '__main__':
    unittest.main()
