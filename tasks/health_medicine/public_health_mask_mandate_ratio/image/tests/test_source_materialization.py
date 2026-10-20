"""Exercise isolated task assets and the pinned public R source build."""

import hashlib
import importlib.util
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import py7zr

IMAGE = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, IMAGE / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def digest(data):
    return hashlib.sha256(data).hexdigest()


installer = load('mask_r_installer', 'install-source-r-packages.py')
fetcher = load('mask_r_fetcher', 'fetch-r-sources.py')


class SourceBuildTests(unittest.TestCase):
    def test_installer_limits_legacy_flags_to_pinned_spatial(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source, site, recommended = root / 'src', root / 'site', root / 'recommended'
            source.mkdir()
            packages = []
            data = b'source archive'
            for i in range(31):
                name = 'spatial' if i == 5 else f'Package{i}'
                version = '7.3-15' if name == 'spatial' else '1.0'
                (source / f'{name}_{version}.tar.gz').write_bytes(data)
                packages.append({'name': name, 'version': version, 'sha256': digest(data),
                                 'library': 'recommended' if i < 15 else 'site',
                                 'dependencies': [packages[-1]['name']] if packages else []})
            lock = root / 'lock.json'
            lock.write_text(json.dumps({'version': 1, 'packages': packages}))
            calls = []

            def run(command, check, env=None):
                calls.append((command, env))
                if command[0] == 'R':
                    (site / Path(command[-1]).name.split('_', 1)[0]).mkdir()

            with patch.object(installer.subprocess, 'run', side_effect=run):
                installer.install(lock, source, recommended, site)
            self.assertEqual(len(calls), 32)
            for command, env in calls[:31]:
                if Path(command[-1]).name.startswith('spatial_'):
                    self.assertEqual(env['PKG_CPPFLAGS'], '-DSfloat=double -DSint=int')
                else:
                    self.assertIsNone(env)
            self.assertEqual(len(list(recommended.iterdir())), 15)
            self.assertEqual(len(list(site.iterdir())), 16)

    def test_installer_rejects_wrong_dependency_order(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            packages = [{'name': f'P{i}', 'version': '1.0', 'sha256': '0' * 64,
                         'library': 'site', 'dependencies': ['P30'] if i == 0 else []}
                        for i in range(31)]
            lock = root / 'lock.json'
            lock.write_text(json.dumps({'version': 1, 'packages': packages}))
            with patch.object(installer.subprocess, 'run') as run, self.assertRaisesRegex(ValueError, 'dependency order'):
                installer.install(lock, root / 'src', root / 'recommended', root / 'site')
            run.assert_not_called()

    def test_fetch_rejects_bad_hash_and_untrusted_host(self):
        class Opener:
            def open(self, request, timeout):
                return io.BytesIO(b'bad archive')

        with tempfile.TemporaryDirectory() as d:
            target = Path(d) / 'package.tar.gz'
            with patch.object(fetcher.urllib.request, 'build_opener', return_value=Opener()), self.assertRaises(ValueError):
                fetcher.fetch(('https://packagemanager.posit.co/cran/a', '0' * 64, target))
            self.assertEqual(list(Path(d).iterdir()), [])
        fetcher.check_url('https://packagemanager.posit.co/cran/a')
        fetcher.check_url('https://rspm-sync.rstudio.com/a', redirect=True)
        for url in ('http://packagemanager.posit.co/a', 'https://evil.invalid/a', 'https://rspm-sync.rstudio.com/a'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                fetcher.check_url(url)


class MaterializationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        root = Path(self.temporary.name)
        self.task = root / 'task'
        self.image = self.task / 'image'
        self.image.mkdir(parents=True)
        (self.task / 'verify').mkdir()
        (self.task / 'oracle').mkdir()
        shutil.copyfile(IMAGE / 'materialize_assets.py', self.image / 'materialize_assets.py')
        spec = importlib.util.spec_from_file_location('mask_materializer_staged', self.image / 'materialize_assets.py')
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        reference = b'private verifier reference'
        manifest = b'private source manifest'
        (root / 'reference_output.json').write_bytes(reference)
        (root / 'source_manifest.json').write_bytes(manifest)
        archive = root / 'reference.7z'
        with py7zr.SevenZipFile(archive, 'w', password='test-secret') as packed:
            packed.write(root / 'reference_output.json', 'reference_output.json')
            packed.write(root / 'source_manifest.json', 'source_manifest.json')
        self.data = b'visible task input'
        self.archive = archive.read_bytes()
        self.manifest = {'version': 1, 'task': 'task', 'release': 'gs://example/',
                         'release_files': {'input/example.txt': digest(self.data)},
                         'reference_archive_sha256': digest(self.archive),
                         'reference_files': {'reference_output.json': digest(reference),
                                             'source_manifest.json': digest(manifest)}}
        (self.image / 'asset-sources.json').write_text(json.dumps(self.manifest))

    def tearDown(self):
        self.temporary.cleanup()

    def materialize(self):
        def gcloud(command, stdout, check):
            stdout.write(self.archive if command[-1].endswith('reference.7z') else self.data)
        with patch.dict(os.environ, {'ALE_REFERENCE_ARCHIVE_PASSWORD': 'test-secret'}), patch.object(self.module.subprocess, 'run', side_effect=gcloud):
            self.module.main()

    def test_isolated_assets_and_no_overwrite(self):
        self.materialize()
        self.assertEqual((self.image / 'assets/input/example.txt').read_bytes(), self.data)
        self.assertEqual((self.task / 'verify/assets/reference_output.json').read_bytes(), b'private verifier reference')
        self.assertEqual((self.task / 'oracle/assets/results.json').read_bytes(), b'private verifier reference')
        self.assertFalse((self.image / 'assets/r').exists())
        self.assertFalse((self.image / 'assets/r-src').exists())
        self.assertFalse((self.image / 'assets/reference_output.json').exists())
        with self.assertRaises(FileExistsError):
            self.materialize()

    def test_hash_failure_removes_staging(self):
        self.manifest['release_files']['input/example.txt'] = '0' * 64
        (self.image / 'asset-sources.json').write_text(json.dumps(self.manifest))
        with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
            self.materialize()
        self.assertFalse((self.image / 'assets').exists())
        self.assertFalse((self.task / 'verify/assets').exists())
        self.assertEqual(list(self.task.glob('.mask-assets-*')), [])


if __name__ == '__main__':
    unittest.main()
