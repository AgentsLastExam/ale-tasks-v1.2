"""Extract the pinned Ubuntu Ardour 6.9 headers for the batch helper build."""
from __future__ import annotations

import hashlib
import os
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path, PurePosixPath

URL = 'https://archive.ubuntu.com/ubuntu/pool/universe/a/ardour/ardour_6.9.0+ds0.orig.tar.xz'
SHA256 = '398dcaf9cdb738ddf9959cd9c52975b798b0b2d9add23ac2648071e689f70802'
PREFIXES = {
    'Ardour-6.9.0/libs/ardour/ardour/': 'ardour',
    'Ardour-6.9.0/libs/pbd/pbd/': 'pbd',
}
EXPECTED_HEADERS = 419
CHUNK_SIZE = 1024 * 1024


def identity(file):
    info = os.fstat(file.fileno())
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def extract(source: Path, destination: Path) -> None:
    if source.is_symlink() or not source.is_file():
        raise ValueError('Ardour source archive must be a regular file')
    with source.open('rb') as file:
        before = identity(file)
        digest = hashlib.sha256()
        for block in iter(lambda: file.read(CHUNK_SIZE), b''):
            digest.update(block)
        if digest.hexdigest() != SHA256:
            raise ValueError('Ardour source archive SHA-256 mismatch')
        file.seek(0)
        names = set()
        with tarfile.open(fileobj=file, mode='r:xz') as archive:
            for member in archive:
                for prefix, category in PREFIXES.items():
                    if not member.name.startswith(prefix) or not member.name.endswith(('.h', '.hpp')):
                        continue
                    name = PurePosixPath(member.name[len(prefix):])
                    if not member.isfile() or name.is_absolute() or not name.parts or '..' in name.parts:
                        raise ValueError('Invalid Ardour header in source archive')
                    path = destination / category / name
                    if path in names:
                        raise ValueError('Duplicate Ardour header in source archive')
                    names.add(path)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    with archive.extractfile(member) as content, path.open('xb') as output:
                        for block in iter(lambda: content.read(CHUNK_SIZE), b''):
                            output.write(block)
                    break
        if len(names) != EXPECTED_HEADERS or identity(file) != before:
            raise ValueError('Ardour source archive changed or has an unexpected header inventory')


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit('Usage: rebuild_batch_headers.py OUTPUT_DIRECTORY')
    destination = Path(sys.argv[1]).absolute()
    if destination.exists() or destination.is_symlink():
        raise FileExistsError('Refusing to overwrite an existing output directory')
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.ale-ardour-', dir=destination.parent) as directory:
        temp = Path(directory)
        local = os.environ.get('ALE_V11_ARDOUR_ARCHIVE')
        source = Path(local) if local else temp / 'ardour.tar.xz'
        if not local:
            with urllib.request.urlopen(URL, timeout=180) as response, source.open('xb') as output:
                for block in iter(lambda: response.read(CHUNK_SIZE), b''):
                    output.write(block)
        staging = temp / 'headers'
        staging.mkdir()
        extract(source, staging)
        os.replace(staging, destination)


if __name__ == '__main__':
    main()
