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


class MaterialsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        base = Path(self.temp.name)
        self.task = base / 'task'
        self.image = self.task / 'image'
        self.image.mkdir(parents=True)
        (self.task / 'verify').mkdir()
        (self.task / 'oracle').mkdir()
        module_path = self.image / 'materialize_assets.py'
        shutil.copyfile(ORIGINAL, module_path)
        spec = importlib.util.spec_from_file_location('staged_materials', module_path)
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        self.release = {'input/silicon/Si.UPF': b'public input', 'software/launch_qe_bgw.sh': b'#!/bin/sh\n'}
        self.refs = {'silicon/bandstructure.dat': b'gold bands', 'silicon/eqp.dat': b'gold energies', 'silicon/bandstructure_inteqp.png': b'gold plot'}
        source = base / 'refs'
        source.mkdir()
        archive = base / 'reference.7z'
        with py7zr.SevenZipFile(archive, 'w', password='test-secret') as packed:
            for name, content in self.refs.items():
                file = source / Path(name).name
                file.write_bytes(content)
                packed.write(file, name)
        self.archive = archive.read_bytes()
        self.manifest = {'version': 1, 'task': 'task', 'release_files': {name: digest(value) for name, value in self.release.items()}, 'reference_archive_sha256': digest(self.archive), 'reference_files': {name: digest(value) for name, value in self.refs.items()}, 'qe_bgw_sha256': '0' * 64}
        (self.image / 'asset-sources.json').write_text(json.dumps(self.manifest))

    def tearDown(self):
        self.temp.cleanup()

    def materialize(self, corrupt=False):
        def download(command, stdout, check):
            if command[:3] != ['gcloud', 'storage', 'cat'] or not check:
                raise AssertionError('Unexpected network request')
            name = command[-1].removeprefix(self.module.RELEASE)
            data = self.archive if name == 'reference.7z' else self.release[name]
            stdout.write(b'bad' if corrupt and name == 'reference.7z' else data)
        with patch.dict(os.environ, {'ALE_REFERENCE_ARCHIVE_PASSWORD': 'test-secret'}, clear=True), patch.object(self.module.subprocess, 'run', side_effect=download):
            self.module.main()

    def test_visible_and_protected_assets_are_separate(self):
        self.materialize()
        files = {p.relative_to(self.task).as_posix() for stage in ('image', 'verify', 'oracle') for p in (self.task / stage / 'assets').rglob('*') if p.is_file()}
        expected = {'image/assets/' + name for name in self.release}
        expected |= {'verify/assets/' + name for name in self.refs}
        expected |= {'oracle/assets/' + name for name in self.refs}
        self.assertEqual(files, expected)
        self.assertTrue((self.image / 'assets/software/launch_qe_bgw.sh').stat().st_mode & 0o111)
        self.assertEqual((self.task / 'verify/assets/silicon/eqp.dat').read_bytes(), self.refs['silicon/eqp.dat'])

    def test_corrupt_reference_does_not_publish_partial_assets(self):
        with self.assertRaisesRegex(ValueError, 'Reference archive SHA-256 mismatch'):
            self.materialize(corrupt=True)
        self.assertFalse(any((self.task / stage / 'assets').exists() for stage in ('image', 'verify', 'oracle')))
        self.assertFalse(list(self.task.glob('.materials-assets-*')))

    def test_refuses_to_overwrite_existing_assets(self):
        (self.image / 'assets').mkdir()
        with self.assertRaises(FileExistsError):
            self.materialize()


if __name__ == '__main__':
    unittest.main()
