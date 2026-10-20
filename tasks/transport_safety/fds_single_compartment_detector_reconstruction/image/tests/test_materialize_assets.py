import hashlib
import importlib.util
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import py7zr

ORIGINAL = Path(__file__).resolve().parents[1] / 'materialize_assets.py'


def digest(data):
    return hashlib.sha256(data).hexdigest()


class MaterializationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name) / 'task'
        self.image = self.root / 'image'
        self.image.mkdir(parents=True)
        (self.root / 'verify').mkdir()
        shutil.copyfile(ORIGINAL, self.image / 'materialize_assets.py')
        spec = importlib.util.spec_from_file_location('fds_staged_materializer', self.image / 'materialize_assets.py')
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        directory = Path(self.temporary.name)
        reference = b'private evaluation reference'
        (directory / 'answer.json').write_bytes(reference)
        archive = directory / 'reference.7z'
        with py7zr.SevenZipFile(archive, 'w', password='test-secret') as packed:
            packed.write(directory / 'answer.json', 'nested/answer.json')
        self.sources = {
            self.module.RELEASE + 'input/shared.txt': b'visible input',
            self.module.RELEASE + 'software/fds': b'#!/bin/sh\n',
            self.module.RELEASE + 'reference.7z': archive.read_bytes(),
        }
        shared = self.module.RELEASE + 'input/shared.txt'
        software = self.module.RELEASE + 'software/fds'
        protected = self.module.RELEASE + 'reference.7z'
        self.manifest = {'version': 1, 'assets': [
            {'destination': 'image/assets/python314.tar.gz', 'source': self.module.PYTHON, 'sha256': '0' * 64},
            {'destination': 'image/assets/input/shared.txt', 'source': shared, 'sha256': digest(self.sources[shared])},
            {'destination': 'image/assets/input/copy.txt', 'source': shared, 'sha256': digest(self.sources[shared])},
            {'destination': 'image/assets/software/fds', 'source': software, 'sha256': digest(self.sources[software]), 'executable': True},
            {'destination': 'verify/assets/nested/answer.json', 'source': protected, 'sha256': digest(self.sources[protected]), 'format': '7z', 'member': 'nested/answer.json', 'output_sha256': digest(reference)},
        ]}
        (self.image / 'asset-sources.json').write_text(json.dumps(self.manifest))

    def tearDown(self):
        self.temporary.cleanup()

    def download(self, command, *, check, stdout):
        stdout.write(self.sources[command[-1]])

    def materialize(self):
        with patch.dict(os.environ, {'ALE_REFERENCE_ARCHIVE_PASSWORD': 'test-secret'}), patch.object(self.module.subprocess, 'run', side_effect=self.download):
            self.module.main()

    def test_assets_and_reference_are_separate_and_no_overwrite(self):
        self.materialize()
        self.assertEqual((self.image / 'assets/input/shared.txt').read_bytes(), b'visible input')
        self.assertEqual((self.image / 'assets/input/copy.txt').read_bytes(), b'visible input')
        self.assertNotEqual((self.image / 'assets/input/shared.txt').stat().st_ino, (self.image / 'assets/input/copy.txt').stat().st_ino)
        self.assertEqual((self.image / 'assets/software/fds').stat().st_mode & 0o777, 0o755)
        self.assertEqual((self.root / 'verify/assets/nested/answer.json').read_bytes(), b'private evaluation reference')
        self.assertFalse((self.image / 'assets/fds-smv').exists())
        self.assertFalse((self.image / 'assets/python314.tar.gz').exists())
        with self.assertRaises(FileExistsError):
            self.materialize()

    def test_hash_failure_removes_staging(self):
        self.manifest['assets'][1]['sha256'] = '0' * 64
        (self.image / 'asset-sources.json').write_text(json.dumps(self.manifest))
        with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
            self.materialize()
        self.assertFalse((self.image / 'assets').exists())
        self.assertFalse((self.root / 'verify/assets').exists())
        self.assertEqual(list(self.root.glob('.fds-assets-*')), [])


if __name__ == '__main__':
    unittest.main()
