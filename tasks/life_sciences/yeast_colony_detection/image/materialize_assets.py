"""Rebuild the yeast inputs and private scorer fixture from pinned sources."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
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


def obtain(url: str, expected: str, dest: Path) -> None:
    if not url.startswith('gs://ale-data-public/v1.1/'):
        raise ValueError(f'Unexpected source: {url}')
    with dest.open('wb') as stream:
        subprocess.run(['gcloud', 'storage', 'cat', url], stdout=stream, check=True)
    if digest(dest) != expected:
        raise ValueError(f'SHA-256 mismatch for {url}')


def main() -> None:
    image = Path(__file__).resolve().parent
    task = image.parent
    manifest = json.loads((image / 'asset-sources.json').read_text())
    if manifest.get('version') != 1 or manifest['release_root'] != 'gs://ale-data-public/v1.1/life_sciences/yeast_colony_detection/base':
        raise ValueError('Unexpected release asset source')
    roots = [task / stage / 'assets' for stage in ('image', 'verify', 'oracle')]
    if any(root.exists() or root.is_symlink() for root in roots):
        raise FileExistsError('Refusing to overwrite existing task assets')
    password = os.environ.get('ALE_REFERENCE_ARCHIVE_PASSWORD')
    if not password:
        raise ValueError('ALE_REFERENCE_ARCHIVE_PASSWORD is required')
    with tempfile.TemporaryDirectory(prefix='ale-yeast-assets-', dir=task) as directory:
        staging = Path(directory)
        visible = staging / 'image/assets'
        jobs = []
        with ThreadPoolExecutor(max_workers=2) as pool:
            for relative, sha256 in manifest['files'].items():
                path = Path(relative)
                if path.is_absolute() or '..' in path.parts or len(path.parts) != 2 or path.parts[0] not in {'input', 'software'}:
                    raise ValueError('Unexpected release asset path')
                dest = visible / path
                dest.parent.mkdir(parents=True, exist_ok=True)
                jobs.append(pool.submit(obtain, f"{manifest['release_root']}/{relative}", sha256, dest))
            archive = staging / 'reference.7z'
            jobs.append(pool.submit(obtain, f"{manifest['release_root']}/reference.7z", manifest['reference_archive_sha256'], archive))
            for job in jobs:
                job.result()
        with py7zr.SevenZipFile(archive, mode='r', password=password) as z:
            if sorted(z.getnames()) != ['ground_truth', 'ground_truth/RedColonies.csv']:
                raise ValueError('Unexpected reference archive contents')
            z.extractall(path=staging / 'reference')
        gold = staging / 'reference/ground_truth/RedColonies.csv'
        if not gold.is_file() or gold.is_symlink() or digest(gold) != manifest['reference_members']['ground_truth/RedColonies.csv']:
            raise ValueError('Reference hash mismatch')
        for stage in ('verify', 'oracle'):
            dest = staging / stage / 'assets'
            dest.mkdir(parents=True, mode=0o700)
            dest.chmod(0o700)
            link_or_copy(gold, dest / 'RedColonies.csv')
            (dest / 'RedColonies.csv').chmod(0o600)
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == '__main__':
    main()
