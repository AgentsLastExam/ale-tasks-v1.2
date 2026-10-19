"""Restore release inputs, locked R sources, and private evaluator data."""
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
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def link_or_copy(src: str | Path, dst: str | Path) -> str:
    try:
        os.link(src, dst)
    except OSError:
        shutil.copyfile(src, dst)
    return str(dst)


def obtain_package(item: dict, root: Path, cache: Path | None) -> None:
    name, version, sha256, source = (item[k] for k in ('name', 'version', 'sha256', 'source'))
    filename = f'{name}_{version}.tar.gz'
    destination = root / filename
    if cache:
        cached = cache / filename
        if not cached.is_file() or digest(cached) != sha256:
            raise ValueError(f'Missing or mismatched cached package: {filename}')
        link_or_copy(cached, destination)
    elif source.startswith('https://packagemanager.posit.co/cran/'):
        with urllib.request.urlopen(source, timeout=120) as response, destination.open('wb') as stream:
            shutil.copyfileobj(response, stream)
    else:
        raise ValueError(f'Unsupported package source: {source}')
    if digest(destination) != sha256:
        raise ValueError(f'SHA-256 mismatch for {filename}')


def main() -> None:
    image = Path(__file__).resolve().parent
    task = image.parent
    manifest = json.loads((image / 'asset-sources.json').read_text())
    if manifest.get('version') != 1 or manifest['release_root'] != 'gs://ale-data-public/v1.1/health_medicine/ltmle_targeted_bootstrap_simulation_study/base':
        raise ValueError('Unexpected release asset source')
    roots = [task / stage / 'assets' for stage in ('image', 'verify')]
    if any(root.exists() for root in roots):
        raise FileExistsError('Refusing to overwrite existing task assets')
    password = os.environ.get('ALE_REFERENCE_ARCHIVE_PASSWORD')
    if not password:
        raise ValueError('ALE_REFERENCE_ARCHIVE_PASSWORD is required')
    cache_setting = os.environ.get('ALE_V11_LTMLE_PACKAGE_DIR')
    cache = Path(cache_setting).resolve() if cache_setting else None
    packages = json.loads((image / 'r-packages.lock.json').read_text())['packages']
    seen = set()
    for item in packages:
        name, version, sha256 = (item[k] for k in ('name', 'version', 'sha256'))
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9.]*', name) or not re.fullmatch(r'[0-9][A-Za-z0-9.\-]*', version):
            raise ValueError('Invalid R package identity')
        if name in seen or not re.fullmatch(r'[0-9a-f]{64}', sha256):
            raise ValueError('Duplicate R package or invalid SHA-256')
        seen.add(name)
    for filename, sha256 in manifest['inputs'].items():
        path = Path(filename)
        if path.is_absolute() or any(part in {'.', '..'} for part in path.parts) or not path.parts:
            raise ValueError('Unexpected input path')
        if not re.fullmatch(r'[0-9a-f]{64}', sha256):
            raise ValueError('Invalid input SHA-256')
    members = manifest['reference_members']
    if any(Path(name).name != name or name in {'.', '..'} for name in members):
        raise ValueError('Unexpected reference archive member')

    with tempfile.TemporaryDirectory(prefix='ale-ltmle-assets-', dir=task) as directory:
        staging = Path(directory)
        source = manifest['release_root']
        # One bounded recursive copy avoids launching one cloud process per input.
        subprocess.run(['gcloud', 'storage', 'cp', '--recursive', source + '/input', str(staging)], check=True)
        inputs = staging / 'input'
        entries = list(inputs.rglob('*'))
        if any(p.is_symlink() for p in entries):
            raise ValueError('Symlinked release input')
        actual = {p.relative_to(inputs).as_posix() for p in entries if p.is_file()}
        if actual != set(manifest['inputs']):
            raise ValueError('Missing, unexpected, or symlinked release input')
        for filename, sha256 in manifest['inputs'].items():
            if digest(inputs / filename) != sha256:
                raise ValueError(f'SHA-256 mismatch for input {filename}')
        archive = staging / 'reference.7z'
        subprocess.run(['gcloud', 'storage', 'cp', source + '/reference.7z', str(archive)], check=True)
        if digest(archive) != manifest['reference_archive_sha256']:
            raise ValueError('Reference archive SHA-256 mismatch')
        reference = staging / 'reference'
        with py7zr.SevenZipFile(archive, mode='r', password=password) as archive_file:
            if sorted(archive_file.getnames()) != sorted(members):
                raise ValueError('Unexpected reference archive contents')
            archive_file.extractall(path=reference)
        for name, sha256 in members.items():
            path = reference / name
            if not path.is_file() or path.is_symlink() or digest(path) != sha256:
                raise ValueError(f'SHA-256 mismatch for reference member {name}')
            path.chmod(0o600)
        visible = staging / 'image/assets'
        visible.mkdir(parents=True)
        os.replace(inputs, visible / 'input')
        r_src = visible / 'r-src'
        r_src.mkdir()
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(obtain_package, item, r_src, cache) for item in packages]
            for job in jobs:
                job.result()
        private = staging / 'verify/assets'
        private.mkdir(parents=True)
        private.chmod(0o700)
        os.replace(reference, private / 'reference')
        shutil.copytree(visible / 'input', private / 'input', copy_function=link_or_copy)
        shutil.copytree(r_src, private / 'r-src', copy_function=link_or_copy)
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == '__main__':
    main()
