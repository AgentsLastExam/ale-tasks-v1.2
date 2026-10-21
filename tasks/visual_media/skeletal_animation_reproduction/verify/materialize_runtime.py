#!/usr/bin/env python3
"""Rebuild the Windows verifier archive from pinned PyPI sources, offline."""
import argparse
import hashlib
import os
import shutil
import stat
import tempfile
import zipfile
from pathlib import Path

SOURCES = {
    'numpy-2.5.4-cp312-cp312-win_amd64.whl': (
        'a7b1b6353e36a7e50de2973a38d705c88ee93adcf120673cee7f45a4a3fa223a',
        'https://files.pythonhosted.org/packages/12/33/fefe62073dc8acfd0f2b9ed7c003af2f50aa61555e113e6db02b8f79f145/numpy-2.5.4-cp312-cp312-win_amd64.whl'),
    'pillow-12.3.0-cp312-cp312-win_amd64.whl': (
        'a2b55dd6b2a4c4b7d87ffa56bdb33fdc5fdb9a462173861a7bc097f17d91cb09',
        'https://files.pythonhosted.org/packages/45/89/da2f7971a317f83d807fdd4065c0af40208e59e692cc43d315a71a0e96d1/pillow-12.3.0-cp312-cp312-win_amd64.whl'),
}
FFMPEG_SHA256 = '9b299a21fc1ca36ac22e4911f8958404c228e4059583c4651743122a8d0a7e56'
# https://github.com/GyanD/codexffmpeg/releases/expanded_assets/8.1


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
    with tempfile.TemporaryDirectory(prefix='.skeletal-runtime-', dir=output.parent) as directory:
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
                            raise ValueError(f'wheel installation scheme unsupported: {name}')
                        with source.open(item) as stream:
                            put(name, stream)
        # Re-read every archived file before publishing the completed bundle.
        with zipfile.ZipFile(staged) as target:
            if {name.casefold() for name in target.namelist()} != seen:
                raise ValueError('generated archive member set mismatch')
            for path in paths:
                with zipfile.ZipFile(path) as source:
                    for item in source.infolist():
                        if item.is_dir():
                            continue
                        with source.open(item) as original, target.open('python_pkgs/' + item.filename) as copied:
                            if hashlib.file_digest(original, 'sha256').digest() != hashlib.file_digest(copied, 'sha256').digest():
                                raise ValueError(f'generated archive member mismatch: {item.filename}')
        # Hard-link creation refuses to replace an existing destination.
        os.link(staged, output)


def copy_ffmpeg(source, output, expected_sha=FFMPEG_SHA256):
    if not source.is_file() or digest(source) != expected_sha:
        raise ValueError('missing or mismatched FFmpeg source')
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.skeletal-ffmpeg-', dir=output.parent) as directory:
        staged = Path(directory) / 'ffmpeg-8.1.7z'
        with source.open('rb') as incoming, staged.open('xb') as outgoing:
            shutil.copyfileobj(incoming, outgoing, 1024 * 1024)
        if digest(staged) != expected_sha:
            raise ValueError('copied FFmpeg archive mismatch')
        os.link(staged, output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache-dir', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--ffmpeg-source', type=Path, required=True)
    parser.add_argument('--ffmpeg-output', type=Path, required=True)
    args = parser.parse_args()
    paths = checked_sources(args.cache_dir, SOURCES)
    if not args.ffmpeg_source.is_file() or digest(args.ffmpeg_source) != FFMPEG_SHA256:
        raise ValueError('missing or mismatched FFmpeg source')
    for output in (args.output, args.ffmpeg_output):
        if output.exists() or output.is_symlink():
            raise FileExistsError(output)
    build(paths, args.output)
    copy_ffmpeg(args.ffmpeg_source, args.ffmpeg_output)
    print(f'{digest(args.output)}  {args.output}')
    print(f'{digest(args.ffmpeg_output)}  {args.ffmpeg_output}')


if __name__ == '__main__':
    main()
