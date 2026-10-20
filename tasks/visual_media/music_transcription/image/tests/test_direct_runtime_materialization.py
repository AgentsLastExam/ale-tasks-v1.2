import gzip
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


class MaterializerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        base = Path(self.temp.name)
        self.task = base / 'task'
        self.image = self.task / 'image'
        self.image.mkdir(parents=True)
        (self.task / 'verify').mkdir()
        (self.task / 'oracle').mkdir()
        staged = self.image / 'materialize_assets.py'
        shutil.copyfile(ORIGINAL, staged)
        spec = importlib.util.spec_from_file_location('music_materializer_staged', staged)
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        self.release = {'input/reference_song.mp3': b'public audio', 'input/task_brief.json': b'public task brief'}
        self.references = {'notation_reference.json': b'protected notation', 'percussion_articulations.json': b'protected percussion', 'reference.mid': b'protected midi', 'reference.musicxml': b'protected score'}
        refs = base / 'references'
        refs.mkdir()
        for name, data in self.references.items():
            (refs / name).write_bytes(data)
        archive = base / 'reference.7z'
        with py7zr.SevenZipFile(archive, 'w', password='test-secret') as packed:
            for name in self.references:
                packed.write(refs / name, name)
        self.archive = archive.read_bytes()
        self.fixtures = {'fixture.pdf': b'fixture pdf', 'fixture.png': b'fixture png', 'fixture.musicxml.gz': gzip.compress(b'fixture xml', mtime=0)}
        for name, data in self.fixtures.items():
            (self.task / 'oracle' / name).write_bytes(data)
        self.manifest = {'version': 1, 'task': 'task', 'release_files': {k: sha(v) for k, v in self.release.items()}, 'reference_archive_sha256': sha(self.archive), 'reference_files': {k: sha(v) for k, v in self.references.items()}, 'musescore_sha256': '0' * 64, 'oracle_files': {k: sha(v) for k, v in self.fixtures.items()}}
        (self.image / 'asset-sources.json').write_text(json.dumps(self.manifest))

    def tearDown(self):
        self.temp.cleanup()

    def materialize(self, corrupt_reference=False):
        def download(command, stdout, check):
            if command[:3] != ['gcloud', 'storage', 'cat'] or not check:
                raise AssertionError('Unexpected network access')
            name = command[-1].removeprefix(self.module.RELEASE)
            data = self.archive if name == 'reference.7z' else self.release[name]
            stdout.write(b'bad' if corrupt_reference and name == 'reference.7z' else data)
        with patch.dict(os.environ, {'ALE_REFERENCE_ARCHIVE_PASSWORD': 'test-secret'}, clear=True), patch.object(self.module.subprocess, 'run', side_effect=download):
            self.module.main()

    def test_protected_reference_and_fixture_stay_separate(self):
        self.materialize()
        actual = {p.relative_to(self.task).as_posix() for stage in ('image', 'verify', 'oracle') for p in (self.task / stage / 'assets').rglob('*') if p.is_file()}
        expected = {'image/assets/' + name for name in self.release} | {'verify/assets/reference/' + name for name in self.references} | {'verify/assets/task_brief.json', 'oracle/assets/transcription.mid', 'oracle/assets/transcription.pdf', 'oracle/assets/overview.png', 'oracle/assets/transcription.musicxml'}
        self.assertEqual(actual, expected)
        self.assertEqual((self.task / 'oracle/assets/transcription.musicxml').read_bytes(), b'fixture xml')
        self.assertEqual((self.task / 'verify/assets/reference/reference.mid').read_bytes(), b'protected midi')
        self.assertFalse((self.task / 'verify/assets/MuseScore.AppImage').exists())

    def test_tampered_reference_does_not_publish_partial_assets(self):
        with self.assertRaisesRegex(ValueError, 'Reference archive SHA-256 mismatch'):
            self.materialize(corrupt_reference=True)
        self.assertFalse(any((self.task / stage / 'assets').exists() for stage in ('image', 'verify', 'oracle')))
        self.assertFalse(list(self.task.glob('.music-assets-*')))

    def test_tampered_fixture_does_not_publish_partial_assets(self):
        (self.task / 'oracle/fixture.png').write_bytes(b'tampered')
        with self.assertRaisesRegex(ValueError, 'Oracle fixture SHA-256 mismatch'):
            self.materialize()
        self.assertFalse(any((self.task / stage / 'assets').exists() for stage in ('image', 'verify', 'oracle')))

    def test_refuses_to_overwrite_existing_assets(self):
        (self.image / 'assets').mkdir()
        with self.assertRaises(FileExistsError):
            self.materialize()


if __name__ == '__main__':
    unittest.main()
