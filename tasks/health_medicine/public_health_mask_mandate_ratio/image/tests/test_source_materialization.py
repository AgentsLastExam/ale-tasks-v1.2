"""Exercise the independent R source materialization and its cache contract."""

import hashlib
import importlib.util
import io
import json
import sys
import types
from pathlib import Path
from unittest.mock import patch

import pytest


IMAGE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('mask_materializer', IMAGE / 'materialize_assets.py')
materializer = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {'py7zr': types.ModuleType('py7zr')}):
    spec.loader.exec_module(materializer)
installer_spec = importlib.util.spec_from_file_location('mask_r_installer', IMAGE / 'install-source-r-packages.py')
installer = importlib.util.module_from_spec(installer_spec)
installer_spec.loader.exec_module(installer)

DATA = b'locked R package archive'
DIGEST = hashlib.sha256(DATA).hexdigest()


@pytest.fixture
def source_cache(tmp_path, monkeypatch):
    cache = tmp_path / 'cache'
    cache.mkdir()
    packages = []
    for index in range(31):
        name = f'Package{index}'
        (cache / f'{name}_1.0.tar.gz').write_bytes(DATA)
        packages.append({'name': name, 'version': '1.0',
                         'library': 'recommended' if index < 15 else 'site',
                         'dependencies': [f'Package{index - 1}'] if index else [],
                         'source': f'https://packagemanager.posit.co/cran/{name}.tar.gz',
                         'sha256': DIGEST})
    lock = tmp_path / 'lock.json'
    lock.write_text(json.dumps({'version': 1, 'r_base_core_version': '4.5.3-1.2204.0',
                                'packages': packages}))
    monkeypatch.setenv('ALE_V11_MASK_PACKAGE_DIR', str(cache))
    return cache, lock, packages


def test_partial_cache_reuses_verified_packages_and_downloads_missing(source_cache, tmp_path, monkeypatch):
    cache, lock, _ = source_cache
    (cache / 'Package3_1.0.tar.gz').unlink()
    requested = []

    def download(url, timeout):
        requested.append(url)
        return io.BytesIO(DATA)

    monkeypatch.setattr(materializer.urllib.request, 'urlopen', download)
    destination = tmp_path / 'r-src'
    materializer.stage_source_packages(lock, destination)
    assert requested == ['https://packagemanager.posit.co/cran/Package3.tar.gz']
    assert len(list(destination.iterdir())) == 31
    assert (destination / 'Package0_1.0.tar.gz').stat().st_ino == (cache / 'Package0_1.0.tar.gz').stat().st_ino
    assert (destination / 'Package3_1.0.tar.gz').read_bytes() == DATA


def test_corrupt_cached_source_fails(source_cache, tmp_path, monkeypatch):
    cache, lock, _ = source_cache
    (cache / 'Package0_1.0.tar.gz').write_bytes(b'corrupt')
    monkeypatch.setattr(materializer.urllib.request, 'urlopen', lambda *args, **kwargs: pytest.fail('unexpected network download'))
    with pytest.raises(ValueError, match='Cached package SHA-256 mismatch'):
        materializer.stage_source_packages(lock, tmp_path / 'r-src')


def test_installer_checks_order_and_keeps_recommended_packages_separate(source_cache, tmp_path, monkeypatch):
    cache, lock, packages = source_cache
    site, recommended = tmp_path / 'site', tmp_path / 'recommended'
    calls = []

    def run(command, check):
        calls.append(command[0])
        if command[0] == 'R':
            name = Path(command[-1]).name.split('_', 1)[0]
            (site / name).mkdir()
        else:
            assert command[0] == 'Rscript' and len(list(site.iterdir())) == 31

    monkeypatch.setattr(installer.subprocess, 'run', run)
    installer.install(lock, cache, recommended, site)
    assert calls == ['R'] * 31 + ['Rscript']
    assert {p.name for p in recommended.iterdir()} == {p['name'] for p in packages[:15]}
    assert {p.name for p in site.iterdir()} == {p['name'] for p in packages[15:]}


def test_installer_rejects_incorrect_dependency_order(source_cache, tmp_path, monkeypatch):
    cache, lock, _ = source_cache
    data = json.loads(lock.read_text())
    data['packages'][0]['dependencies'] = ['Package30']
    lock.write_text(json.dumps(data))
    monkeypatch.setattr(installer.subprocess, 'run', lambda *args, **kwargs: pytest.fail('started R with invalid dependency order'))
    with pytest.raises(ValueError, match='dependency order'):
        installer.install(lock, cache, tmp_path / 'recommended', tmp_path / 'site')


@pytest.mark.parametrize('source_runtime', [False, True])
def test_runtime_modes_keep_task_data_and_reference_separate(source_cache, tmp_path, monkeypatch, source_runtime):
    cache, lock, _ = source_cache
    task = tmp_path / 'task'
    image = task / 'image'
    image.mkdir(parents=True)
    (task / 'verify').mkdir()
    (task / 'oracle').mkdir()
    (image / 'source-r-packages.lock.json').write_bytes(lock.read_bytes())
    input_data, archive_data, reference_data = b'visible input', b'archive', b'private reference'
    sha = lambda data: hashlib.sha256(data).hexdigest()
    (image / 'asset-sources.json').write_text(json.dumps({
        'version': 1, 'task': 'task', 'release': 'gs://example/',
        'release_files': {'input/example.txt': sha(input_data)},
        'r_runtime_sha256': 'unused', 'reference_archive_sha256': sha(archive_data),
        'reference_files': {'reference_output.json': sha(reference_data)},
    }))
    monkeypatch.setattr(materializer, '__file__', str(image / 'materialize_assets.py'))
    monkeypatch.setenv('ALE_REFERENCE_ARCHIVE_PASSWORD', 'test-password')
    monkeypatch.setattr(sys, 'argv', ['materialize'] + (['--source-runtime'] if source_runtime else []))

    def gcloud(command, stdout, check):
        stdout.write(archive_data if command[-1].endswith('reference.7z') else input_data)

    monkeypatch.setattr(materializer.subprocess, 'run', gcloud)

    class Archive:
        def __init__(self, path, password):
            assert password == 'test-password'

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def list(self):
            return [types.SimpleNamespace(filename='reference_output.json', is_directory=False)]

        def extract(self, path, targets):
            path.mkdir(parents=True)
            (path / 'reference_output.json').write_bytes(reference_data)

    monkeypatch.setattr(materializer.py7zr, 'SevenZipFile', Archive, raising=False)
    if source_runtime:
        monkeypatch.setattr(materializer, 'get_runtime', lambda *_: pytest.fail('source mode used VM runtime'))
    else:
        monkeypatch.setattr(materializer, 'stage_source_packages', lambda *_: pytest.fail('default mode fetched R sources'))
        monkeypatch.setattr(materializer, 'get_runtime', lambda *_: tmp_path / 'runtime')
        monkeypatch.setattr(materializer, 'unpack_runtime', lambda _, dest: dest.mkdir())

    materializer.main()
    assert (image / 'assets/input/example.txt').read_bytes() == input_data
    assert (task / 'verify/assets/reference_output.json').read_bytes() == reference_data
    assert (task / 'oracle/assets/results.json').read_bytes() == reference_data
    assert (image / ('assets/r-src' if source_runtime else 'assets/r')).is_dir()
    assert not (image / 'assets/reference_output.json').exists()
