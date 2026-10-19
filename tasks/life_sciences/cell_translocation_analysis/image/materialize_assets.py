"""Rebuild cell translocation inputs, pinned runtime archives and private scorer fixture."""
from __future__ import annotations
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import py7zr


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(chunk)
    return value.hexdigest()


def link_or_copy(source: Path, dest: Path) -> None:
    try:
        os.link(source, dest)
    except OSError:
        shutil.copyfile(source, dest)


def obtain(url: str, expected: str, dest: Path, cached: Path | None = None) -> None:
    if cached:
        if not cached.is_file() or digest(cached) != expected:
            raise ValueError(f'Missing or invalid cached archive: {cached.name}')
        link_or_copy(cached, dest)
    else:
        with dest.open('wb') as stream:
            if url.startswith('gs://ale-data-public/v1.1/'):
                subprocess.run(['gcloud', 'storage', 'cat', url], stdout=stream, check=True)
            elif url.startswith((
                'https://files.pythonhosted.org/', 'https://extras.wxpython.org/',
                'https://snapshot.ubuntu.com/ubuntu/',
            )):
                with urllib.request.urlopen(url, timeout=120) as response:
                    shutil.copyfileobj(response, stream)
            else:
                raise ValueError(f'Unexpected source: {url}')
    if digest(dest) != expected:
        raise ValueError(f'SHA-256 mismatch for {url}')


def main() -> None:
    image = Path(__file__).resolve().parent
    task = image.parent
    manifest = json.loads((image / 'asset-sources.json').read_text())
    if manifest.get('version') != 1 or manifest['release_root'] != 'gs://ale-data-public/v1.1/life_sciences/cell_translocation_analysis/base':
        raise ValueError('Unexpected release asset source')
    roots = [task / stage / 'assets' for stage in ('image', 'verify', 'oracle')]
    if any(root.exists() or root.is_symlink() for root in roots):
        raise FileExistsError('Refusing to overwrite existing task assets')
    password = os.environ.get('ALE_REFERENCE_ARCHIVE_PASSWORD')
    if not password:
        raise ValueError('ALE_REFERENCE_ARCHIVE_PASSWORD is required')
    lock = json.loads((image / 'cellprofiler.lock.json').read_text())
    if lock.get('version') != 1:
        raise ValueError('Unsupported CellProfiler lock')
    packages = lock['packages']
    system_lock = json.loads((image / 'system-packages.lock.json').read_text())
    if system_lock.get('version') != 1:
        raise ValueError('Unsupported Ubuntu package lock')
    system_packages = system_lock['packages']
    cache_setting = os.environ.get('ALE_V11_CELLPROFILER_PACKAGE_DIR')
    cache = Path(cache_setting).resolve() if cache_setting else None
    seen = set()
    for item in packages:
        name, filename, sha256 = item['name'], item['file'], item['sha256']
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', name) or Path(filename).name != filename:
            raise ValueError('Invalid package identity or filename')
        if name.lower() in seen or not re.fullmatch(r'[0-9a-f]{64}', sha256):
            raise ValueError('Duplicate package or invalid hash')
        seen.add(name.lower())
    system_seen = set()
    for item in system_packages:
        filename, sha256 = item['filename'], item['sha256']
        if Path(filename).name != filename or filename in system_seen or not re.fullmatch(r'[0-9a-f]{64}', sha256):
            raise ValueError('Invalid or duplicate Ubuntu package archive')
        system_seen.add(filename)
    with tempfile.TemporaryDirectory(prefix='ale-yeast-assets-', dir=task) as directory:
        staging = Path(directory)
        visible = staging / 'image/assets'
        wheels = visible / 'packages'
        wheels.mkdir(parents=True)
        system_debs = visible / 'system-debs'
        system_debs.mkdir(parents=True)
        jobs = []
        with ThreadPoolExecutor(max_workers=2) as pool:
            for relative, sha256 in manifest['files'].items():
                path = Path(relative)
                if (path.is_absolute() or '..' in path.parts or len(path.parts) < 2
                        or str(path) != relative or '\\' in relative or path.parts[0] not in {'input', 'software'}):
                    raise ValueError('Unexpected release asset path')
                dest = visible / path
                dest.parent.mkdir(parents=True, exist_ok=True)
                jobs.append(pool.submit(obtain, f"{manifest['release_root']}/{relative}", sha256, dest))
            archive = staging / 'reference.7z'
            jobs.append(pool.submit(obtain, f"{manifest['release_root']}/reference.7z", manifest['reference_archive_sha256'], archive))
            for item in packages:
                filename = item['file']
                jobs.append(pool.submit(obtain, item['url'], item['sha256'], wheels / filename, cache / filename if cache else None))
            for item in system_packages:
                filename = item['filename']
                jobs.append(pool.submit(obtain, item['url'], item['sha256'], system_debs / filename, cache / filename if cache and (cache / filename).is_file() else None))
            for job in jobs:
                job.result()
        with py7zr.SevenZipFile(archive, mode='r', password=password) as z:
            if sorted(z.getnames()) != sorted(manifest['reference_members']):
                raise ValueError('Unexpected reference archive contents')
            z.extractall(path=staging / 'reference')
        for name, expected in manifest['reference_members'].items():
            if Path(name).name != name:
                raise ValueError('Unexpected reference filename')
            gold = staging / 'reference' / name
            if not gold.is_file() or gold.is_symlink() or digest(gold) != expected:
                raise ValueError('Reference hash mismatch')
        for stage in ('verify', 'oracle'):
            dest = staging / stage / 'assets'
            dest.mkdir(parents=True, mode=0o700)
            dest.chmod(0o700)
            for name in manifest['reference_members']:
                link_or_copy(staging / 'reference' / name, dest / name)
                (dest / name).chmod(0o600)
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == '__main__':
    main()
