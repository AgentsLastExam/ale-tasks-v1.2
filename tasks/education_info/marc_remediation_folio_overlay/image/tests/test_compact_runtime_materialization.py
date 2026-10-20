import hashlib
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import py7zr

ORIGINAL = Path(__file__).resolve().parents[1] / 'materialize_assets.py'


def digest(data):
    return hashlib.sha256(data).hexdigest()


class MaterializerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.task = root / 'task'
        self.image = self.task / 'image'
        self.image.mkdir(parents=True)
        (self.task / 'verify').mkdir()
        (self.task / 'oracle').mkdir()
        shutil.copyfile(ORIGINAL, self.image / 'materialize_assets.py')
        spec = importlib.util.spec_from_file_location('marc_materializer_staged', self.image / 'materialize_assets.py')
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        self.solution = b'historical solution fixture'
        (self.task / 'oracle/reference_solution.py').write_bytes(self.solution)
        self.files = {'input/starter_project/scripts/remediate_catalog.py': b'starter script',
                      'input/starter_project/input/public_case/data.csv': b'visible case',
                      'software/python3.12': b'python wrapper'}
        self.references = {'evaluator/evaluate.py': b'private evaluator',
                           'stage1_manifest.json': b'private manifest'}
        refroot = root / 'references'
        for name, data in self.references.items():
            p = refroot / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        archive = root / 'reference.7z'
        with py7zr.SevenZipFile(archive, 'w', password='test-secret') as packed:
            for name in self.references:
                packed.write(refroot / name, name)
        self.archive = archive.read_bytes()
        self.runtime = root / 'python.tar.gz'
        self.runtime.write_bytes(b'pinned runtime bytes')
        self.manifest = {'version': 1, 'task': 'task', 'release': 'gs://example/',
                         'release_files': {name: digest(data) for name, data in self.files.items()},
                         'reference_archive_sha256': digest(self.archive),
                         'reference_files': {name: digest(data) for name, data in self.references.items()},
                         'python_runtime_sha256': digest(self.runtime.read_bytes()),
                         'reference_solution_sha256': digest(self.solution)}
        (self.image / 'asset-sources.json').write_text(json.dumps(self.manifest))

    def tearDown(self):
        self.temp.cleanup()

    def materialize(self, source=False):
        def gcloud(command, stdout, check):
            name = command[-1].removeprefix('gs://example/')
            stdout.write(self.archive if name == 'reference.7z' else self.files[name])
        env = {'ALE_REFERENCE_ARCHIVE_PASSWORD': 'test-secret', 'ALE_V11_PYTHON_RUNTIME_ARCHIVE': str(self.runtime)}
        with patch.dict(os.environ, env), patch.object(self.module.subprocess, 'run', side_effect=gcloud), patch.object(sys, 'argv', ['materialize'] + (['--source-runtime'] if source else [])):
            self.module.main()

    def test_compact_runtime_is_shared_only_between_staged_contexts(self):
        self.materialize()
        a = self.image / 'assets/python312-vm.tar.gz'
        b = self.task / 'verify/assets/python312-vm.tar.gz'
        self.assertEqual(a.read_bytes(), self.runtime.read_bytes())
        self.assertEqual(a.stat().st_ino, b.stat().st_ino)
        self.assertNotEqual(a.stat().st_ino, self.runtime.stat().st_ino)
        self.assertFalse((self.image / 'assets/python3.12-stdlib').exists())
        self.assertEqual((self.task / 'oracle/assets/scripts/remediate_catalog.py').read_bytes(), self.solution)
        self.assertEqual((self.task / 'verify/assets/evaluator/evaluate.py').read_bytes(), b'private evaluator')
        self.assertFalse((self.image / 'assets/evaluator').exists())
        with self.assertRaises(FileExistsError):
            self.materialize()

    def test_release_download_is_moved_into_the_shared_contexts(self):
        def download(command, check, stdout=None):
            if command[0] == 'gh':
                target = Path(command[command.index('--dir') + 1]) / self.module.RUNTIME_ASSET
                target.write_bytes(self.runtime.read_bytes())
            else:
                name = command[-1].removeprefix('gs://example/')
                stdout.write(self.archive if name == 'reference.7z' else self.files[name])

        with patch.dict(os.environ, {'ALE_REFERENCE_ARCHIVE_PASSWORD': 'test-secret'}, clear=True), patch.object(self.module.subprocess, 'run', side_effect=download), patch.object(sys, 'argv', ['materialize']):
            self.module.main()
        image = self.image / 'assets/python312-vm.tar.gz'
        verifier = self.task / 'verify/assets/python312-vm.tar.gz'
        self.assertEqual(image.read_bytes(), self.runtime.read_bytes())
        self.assertEqual(image.stat().st_ino, verifier.stat().st_ino)
        self.assertEqual(list(self.task.glob('.marc-assets-*')), [])

    def test_source_mode_does_not_stage_vm_runtime(self):
        self.materialize(source=True)
        self.assertFalse((self.image / 'assets/python312-vm.tar.gz').exists())
        self.assertFalse((self.task / 'verify/assets/python312-vm.tar.gz').exists())

    def test_invalid_runtime_cleans_staging(self):
        self.runtime.write_bytes(b'wrong runtime')
        with self.assertRaisesRegex(ValueError, 'runtime archive SHA-256 mismatch'):
            self.materialize()
        self.assertFalse((self.image / 'assets').exists())
        self.assertFalse((self.task / 'verify/assets').exists())
        self.assertEqual(list(self.task.glob('.marc-assets-*')), [])


if __name__ == '__main__':
    unittest.main()
