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
        spec = importlib.util.spec_from_file_location('legal_materializer_staged', self.image / 'materialize_assets.py')
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        self.files = {'input/cases.json': b'visible cases', 'software/python3.12': b'python wrapper'}
        self.references = {'answer_key.json': json.dumps({'cases': {'one': {'fee': 12}}}).encode(),
                           'stage1_manifest.json': b'private manifest'}
        refroot = root / 'references'
        refroot.mkdir()
        for name, data in self.references.items():
            (refroot / name).write_bytes(data)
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
                         'python_runtime_sha256': digest(self.runtime.read_bytes())}
        (self.image / 'asset-sources.json').write_text(json.dumps(self.manifest))

    def tearDown(self):
        self.temp.cleanup()

    def materialize(self, source=False, local=True):
        def download(command, check, stdout=None):
            if command[0] == 'gh':
                target = Path(command[command.index('--dir') + 1]) / self.module.RUNTIME_ASSET
                target.write_bytes(self.runtime.read_bytes())
            else:
                name = command[-1].removeprefix('gs://example/')
                stdout.write(self.archive if name == 'reference.7z' else self.files[name])
        env = {'ALE_REFERENCE_ARCHIVE_PASSWORD': 'test-secret'}
        if local:
            env['ALE_V11_PYTHON_RUNTIME_ARCHIVE'] = str(self.runtime)
        with patch.dict(os.environ, env, clear=True), patch.object(self.module.subprocess, 'run', side_effect=download), patch.object(sys, 'argv', ['materialize'] + (['--source-runtime'] if source else [])):
            self.module.main()

    def test_compact_runtime_and_isolated_reference(self):
        self.materialize()
        staged = self.image / 'assets/python312-vm.tar.gz'
        self.assertEqual(staged.read_bytes(), self.runtime.read_bytes())
        self.assertNotEqual(staged.stat().st_ino, self.runtime.stat().st_ino)
        self.assertFalse((self.image / 'assets/python3.12-stdlib').exists())
        self.assertEqual((self.task / 'verify/assets/answer_key.json').read_bytes(), self.references['answer_key.json'])
        output = json.loads((self.task / 'oracle/assets/arbitration_fee_results.json').read_text())
        self.assertEqual(output, {'one': {'fee': 12}})
        self.assertFalse((self.image / 'assets/answer_key.json').exists())
        with self.assertRaises(FileExistsError):
            self.materialize()

    def test_release_download_stages_original_archive(self):
        self.materialize(local=False)
        self.assertEqual((self.image / 'assets/python312-vm.tar.gz').read_bytes(), self.runtime.read_bytes())
        self.assertEqual(list(self.task.glob('.legal-assets-*')), [])

    def test_source_mode_omits_original_runtime(self):
        self.materialize(source=True)
        self.assertFalse((self.image / 'assets/python312-vm.tar.gz').exists())

    def test_hash_failure_cleans_staging(self):
        self.runtime.write_bytes(b'wrong runtime')
        with self.assertRaisesRegex(ValueError, 'runtime archive SHA-256 mismatch'):
            self.materialize()
        self.assertFalse((self.image / 'assets').exists())
        self.assertFalse((self.task / 'verify/assets').exists())
        self.assertEqual(list(self.task.glob('.legal-assets-*')), [])


if __name__ == '__main__':
    unittest.main()
