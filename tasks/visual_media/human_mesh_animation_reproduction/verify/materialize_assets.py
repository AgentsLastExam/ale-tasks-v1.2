#!/usr/bin/env python3
"""Build private human-mesh fixtures from the pinned encrypted v1.1 archive."""

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import tempfile

ARCHIVE_SHA = '4bf3623f33b9713a48cfd5eb4bb92c0397f666b61183dddbbed4f6ede3de3e61'
MANIFEST_SHA = '392e3624bba38e02ca7d111461c72eb0de222451c17f57810a4bac9e127ec317'
ASSETS = ('verify/assets/reference.7z', 'oracle/assets/reference.7z')
FRAMES = {f'mesh_seq/frame_{number:04d}.obj' for number in range(1, 61)}


def digest(path):
    with path.open('rb') as file:
        return hashlib.file_digest(file, 'sha256').hexdigest()


def read_listing(binary, archive, password):
    result = subprocess.run([binary, 'l', '-slt', str(archive)], input=(password + '\n').encode(),
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True)
    records = []
    for block in result.stdout.decode('utf-8').split('\n\n'):
        fields = dict(line.split(' = ', 1) for line in block.splitlines() if ' = ' in line)
        if not fields.get('Attributes', '').startswith('A -'):
            continue
        name = fields['Path']
        parts = PurePosixPath(name).parts
        if (not name or name.startswith('/') or '\\' in name or ':' in name or
                any(part in ('', '.', '..') for part in name.split('/')) or not parts):
            raise ValueError('unsafe reference member')
        records.append((name, int(fields['Size']), fields.get('CRC', '')))
    encoded = json.dumps(records, separators=(',', ':')).encode()
    if (len(records) != 63 or len({name.casefold() for name, _, _ in records}) != 63 or
            hashlib.sha256(encoded).hexdigest() != MANIFEST_SHA):
        raise ValueError('unexpected reference member manifest')
    if not FRAMES.issubset({name for name, _, _ in records}):
        raise ValueError('missing expected frames')
    return records


def materialize(archive, destination, binary, password):
    for path in ASSETS:
        target = destination / path
        if target.exists() or target.is_symlink():
            raise FileExistsError(target)
    if digest(archive) != ARCHIVE_SHA:
        raise ValueError('reference archive SHA-256 mismatch')
    records = read_listing(binary, archive, password)
    destination.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.humanmesh-assets-', dir=destination) as directory:
        stage = Path(directory)
        source = stage / 'source'
        source.mkdir()
        proc = subprocess.run([binary, 'x', '-bd', '-bso0', '-bsp0', '-mmt=1',
                               str(archive), f'-o{source}', '-y'],
                              input=(password + '\n').encode(), stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, check=True)
        del proc
        for name, size, _ in records:
            path = source / name
            if path.is_symlink() or not path.is_file() or path.stat().st_size != size:
                raise ValueError('missing or invalid extracted source')
        staged_files = []
        for rel, include_scene in ((ASSETS[0], False), (ASSETS[1], True)):
            staged = stage / ('oracle.7z' if include_scene else 'verifier.7z')
            names = sorted(FRAMES | ({'final.blend'} if include_scene else set()))
            subprocess.run([binary, 'a', '-t7z', '-m0=lzma2', '-mx=5', '-mmt=1',
                            str(staged), *names], cwd=source, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, check=True)
            listing = subprocess.run([binary, 'l', '-slt', str(staged)], stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, check=True).stdout.decode('utf-8')
            ordered = []
            for block in listing.split('\n\n'):
                fields = dict(line.split(' = ', 1) for line in block.splitlines() if ' = ' in line)
                if fields.get('Attributes', '').startswith('A -'):
                    ordered.append(fields['Path'])
            if len(ordered) != len(names) or set(ordered) != set(names):
                raise ValueError('output archive member set mismatch')
            # Confirm every archived byte matches the authenticated source.
            stream = subprocess.Popen([binary, 'x', '-so', '-bd', '-bso0', '-bsp0', '-mmt=1',
                                       str(staged)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            try:
                assert stream.stdout
                for name in ordered:
                    size = (source / name).stat().st_size
                    checksum = hashlib.sha256()
                    while size:
                        chunk = stream.stdout.read(min(size, 1048576))
                        if not chunk:
                            raise ValueError('truncated output archive')
                        checksum.update(chunk)
                        size -= len(chunk)
                    if checksum.hexdigest() != digest(source / name):
                        raise ValueError('output member hash mismatch')
                if stream.stdout.read(1) or stream.wait(timeout=120):
                    raise ValueError('unexpected archive output')
            finally:
                if stream.poll() is None:
                    stream.kill()
                    stream.wait()
                if stream.stdout:
                    stream.stdout.close()
            staged_files.append((rel, staged))
        for rel, staged in staged_files:
            target = destination / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            os.link(staged, target)
            target.chmod(0o644)
            print(f'{rel} {target.stat().st_size} {digest(target)}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--task-dir', type=Path, required=True)
    parser.add_argument('--7z', dest='binary', default='7z')
    args = parser.parse_args()
    password = os.environ.get('ALE_REFERENCE_ARCHIVE_PASSWORD')
    if not password or '\n' in password or '\r' in password:
        raise SystemExit('ALE_REFERENCE_ARCHIVE_PASSWORD must be set to a single-line value')
    materialize(args.archive.resolve(), args.task_dir.resolve(), args.binary, password)


if __name__ == '__main__':
    main()
