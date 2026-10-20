#!/usr/bin/env python3
"""Rebuild the Windows verifier archive from pinned PyPI sources, offline."""
import argparse
import hashlib
import json
import os
import shutil
import stat
import tarfile
import tempfile
import zipfile
from pathlib import Path

SOURCES = json.loads((Path(__file__).with_name('runtime_sources.json')).read_text())
SDIST = 'ltspice-1.0.6.tar.gz'
SDIST_FILES = {
    'ltspice-1.0.6/ltspice/__init__.py': 'ltspice/__init__.py',
    'ltspice-1.0.6/ltspice/ltspice.py': 'ltspice/ltspice.py',
    'ltspice-1.0.6/LICENSE.txt': 'licenses/ltspice/LICENSE.txt',
}


def digest(path):
    value = hashlib.sha256()
    with path.open('rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            value.update(block)
    return value.hexdigest()


def checked_sources(cache, sources):
    paths = []
    for name, (sha, _url) in sources.items():
        if Path(name).name != name:
            raise ValueError('unsafe source name')
        path = cache / name
        if not path.is_file() or digest(path) != sha:
            raise ValueError(f'missing or mismatched source: {path}')
        paths.append(path)
    return paths


def safe_name(name):
    if not name or name.startswith('/') or '\\' in name or ':' in name:
        raise ValueError(f'unsafe path: {name!r}')
    parts = name.split('/')
    if any(part in ('', '.', '..') or part.endswith((' ', '.')) for part in parts):
        raise ValueError(f'unsafe path: {name!r}')
    return name


def build(paths, output):
    """Verify source hashes before calling; atomically create a new archive."""
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    seen = set()
    with tempfile.TemporaryDirectory(prefix='.analog-runtime-', dir=output.parent) as directory:
        staged = Path(directory) / 'python_pkgs.zip'
        with zipfile.ZipFile(staged, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as target:
            def put(name, source):
                name = 'python_pkgs/' + safe_name(name)
                if name.casefold() in seen:
                    raise ValueError(f'duplicate archive path: {name}')
                seen.add(name.casefold())
                info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.create_system = 3
                info.external_attr = (stat.S_IFREG | 0o644) << 16
                with target.open(info, 'w', force_zip64=True) as dest:
                    shutil.copyfileobj(source, dest, 1024 * 1024)

            for path in sorted(paths):
                if path.name == SDIST:
                    with tarfile.open(path, 'r:gz') as source:
                        members = source.getmembers()
                        for name, dest in sorted(SDIST_FILES.items()):
                            matching = [item for item in members if item.name == name]
                            if len(matching) != 1 or not matching[0].isfile():
                                raise ValueError(f'unexpected sdist member: {name}')
                            with source.extractfile(matching[0]) as stream:
                                put(dest, stream)
                    continue
                with zipfile.ZipFile(path) as source:
                    for item in sorted(source.infolist(), key=lambda member: member.filename):
                        if item.is_dir():
                            continue
                        name = safe_name(item.filename)
                        mode = item.external_attr >> 16
                        if stat.S_IFMT(mode) not in (0, stat.S_IFREG):
                            raise ValueError(f'non-regular member: {name}')
                        parts = name.split('/')
                        if any(part.endswith('.data') for part in parts):
                            if name == 'fonttools-4.67.0.data/data/share/man/man1/ttx.1':
                                name = 'share/man/man1/ttx.1'
                            else:
                                raise ValueError(f'wheel installation scheme unsupported: {name}')
                        with source.open(item) as stream:
                            put(name, stream)
        # Hard-link creation refuses to replace an existing destination.
        os.link(staged, output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache-dir', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    build(checked_sources(args.cache_dir, SOURCES), args.output)
    print(f'{digest(args.output)}  {args.output}')


if __name__ == '__main__':
    main()
