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


def sha(data):
    return hashlib.sha256(data).hexdigest()


class MaterializationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name) / 'task'
        self.image = self.root / 'image'
        self.image.mkdir(parents=True)
        (self.root / 'verify').mkdir()
        (self.root / 'oracle').mkdir()
        shutil.copyfile(ORIGINAL, self.image / 'materialize_assets.py')
        spec = importlib.util.spec_from_file_location('sap_staged_materializer', self.image / 'materialize_assets.py')
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        self.inputs = {'protocol.json': b'{}', 'notes.md': b'notes'}
        reference = json.dumps({'sample_size': {}, 'multiple_testing': {}, 'boundaries': [{'look': 1}]}).encode()
        scratch = Path(self.temporary.name)
        (scratch / 'reference_values.json').write_bytes(reference)
        archive = scratch / 'reference.7z'
        with py7zr.SevenZipFile(archive, 'w', password='test-secret') as packed:
            packed.write(scratch / 'reference_values.json', 'reference_values.json')
        self.archive = archive.read_bytes()
        self.manifest = {'version': 1, 'release_root': 'gs://ale-data-public/v1.1/example',
                         'inputs': {name: sha(data) for name, data in self.inputs.items()},
                         'reference_archive_sha256': sha(self.archive),
                         'reference_values_sha256': sha(reference)}
        (self.image / 'asset-sources.json').write_text(json.dumps(self.manifest))

    def tearDown(self):
        self.temporary.cleanup()

    def download(self, command, *, check, stdout):
        source = command[-1]
        if source.endswith('/reference.7z'):
            stdout.write(self.archive)
        else:
            stdout.write(self.inputs[source.rsplit('/', 1)[-1]])

    def materialize(self):
        with patch.dict(os.environ, {'ALE_REFERENCE_ARCHIVE_PASSWORD': 'test-secret'}), patch.object(self.module.subprocess, 'run', side_effect=self.download):
            self.module.main()

    def test_inputs_private_reference_oracle_and_no_overwrite(self):
        self.materialize()
        for name, data in self.inputs.items():
            self.assertEqual((self.image / 'assets/input' / name).read_bytes(), data)
        self.assertFalse((self.image / 'assets/r-src').exists())
        self.assertFalse((self.image / 'assets/v8').exists())
        self.assertEqual((self.root / 'verify/assets/reference_values.json').stat().st_mode & 0o777, 0o600)
        self.assertEqual(len(list((self.root / 'oracle/assets').iterdir())), 8)
        self.assertEqual((self.root / 'oracle/assets').stat().st_mode & 0o777, 0o700)
        with self.assertRaises(FileExistsError):
            self.materialize()

    def test_bad_download_cleans_staging(self):
        self.manifest['inputs']['protocol.json'] = '0' * 64
        (self.image / 'asset-sources.json').write_text(json.dumps(self.manifest))
        with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
            self.materialize()
        for kind in ('image', 'verify', 'oracle'):
            self.assertFalse((self.root / kind / 'assets').exists())
        self.assertEqual(list(self.root.glob('ale-sap-assets-*')), [])


if __name__ == '__main__':
    unittest.main()
