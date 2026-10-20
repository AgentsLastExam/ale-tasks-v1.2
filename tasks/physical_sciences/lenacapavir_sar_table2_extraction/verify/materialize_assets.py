#!/usr/bin/env python3
"""Materialize evaluator assets from the pinned, encrypted v1.1 archive.

Set ALE_REFERENCE_ARCHIVE_PASSWORD in the environment; it is sent to 7z on
stdin and never included in arguments, output, or asset files.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import tempfile
import zipfile

ARCHIVE_SHA = '88c3cacdd402f7cdd86cf2ec2aed1d41455786f43bc0011539be719630b75eb4'
REFERENCE_SHA = 'd103ccec5f2b44a18629e7a882ecb7e924f28b41a11918792681fe05a301ac31'
MEMBER_LIST_SHA = '9af4176120090ac355c62afb2acfb25325b1534185232941b2972a4c1bc278f5'
PREFIX = 'evaluator_env/.venv/Lib/site-packages/'
ROOTS = {'PIL', '_virtualenv.pth', '_virtualenv.py', 'numpy', 'numpy-2.4.4.dist-info',
         'numpy.libs', 'pillow-12.2.0.dist-info', 'rdkit', 'rdkit-2025.9.6.dist-info',
         'rdkit-stubs', 'rdkit.libs'}
ASSET_PATHS = ('verify/assets/python_pkgs.zip', 'verify/assets/reference.csv',
               'oracle/assets/submission.csv')


def digest_file(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def invoke_7z(binary, archive, password, *args):
    return subprocess.run([binary, *args, str(archive)], input=(password + '\n').encode(),
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True)


def members(binary, archive, password):
    listing = invoke_7z(binary, archive, password, 'l', '-slt').stdout.decode('utf-8')
    records = []
    for block in listing.split('\n\n'):
        fields = dict(line.split(' = ', 1) for line in block.splitlines() if ' = ' in line)
        path = fields.get('Path', '')
        if not path.startswith(PREFIX):
            continue
        name = path[len(PREFIX):]
        if not name:
            continue
        parts = PurePosixPath(name).parts
        if (name.startswith('/') or '\\' in name or ':' in name or
            any(part in ('', '.', '..') for part in name.split('/')) or not parts or parts[0] not in ROOTS):
            raise ValueError('unsafe runtime member')
        attrs = fields.get('Attributes', '')
        if attrs.startswith('D d'):
            continue
        if not attrs.startswith('A -'):
            raise ValueError('runtime contains a non-regular member')
        records.append((name, int(fields['Size']), fields.get('CRC', '')))
    if len(records) != 2003 or len({name.casefold() for name, _, _ in records}) != len(records):
        raise ValueError('unexpected or duplicate runtime member set')
    encoded = json.dumps(records, separators=(',', ':')).encode()
    if hashlib.sha256(encoded).hexdigest() != MEMBER_LIST_SHA:
        raise ValueError('runtime member manifest differs from pinned archive')
    return records


def materialize(archive, destination, binary, password):
    # Check before opening the archive or creating any output. A dangling
    # symlink also occupies a destination and must never be overwritten.
    for rel in ASSET_PATHS:
        target = destination / rel
        if target.exists() or target.is_symlink():
            raise FileExistsError(f'asset destination already exists: {target}')
    if digest_file(archive) != ARCHIVE_SHA:
        raise ValueError('reference archive hash mismatch')
    records = members(binary, archive, password)
    reference = invoke_7z(binary, archive, password, 'x', '-so', '-bd', '-bso0', '-bsp0',
                           '-mmt=1', '-i!reference.csv').stdout
    if hashlib.sha256(reference).hexdigest() != REFERENCE_SHA:
        raise ValueError('reference hash mismatch')
    destination.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.lenacapavir-assets-', dir=destination) as tmp:
        staged = Path(tmp)
        archive_zip = staged / 'python_pkgs.zip'
        command = [binary, 'x', '-so', '-bd', '-bso0', '-bsp0', '-mmt=1', str(archive), PREFIX + '*']
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        assert process.stdin and process.stdout
        hashes = {}
        try:
            process.stdin.write((password + '\n').encode())
            process.stdin.close()
            with zipfile.ZipFile(archive_zip, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as out:
                for name, size, _ in records:
                    info = zipfile.ZipInfo('python_pkgs/' + name, (1980, 1, 1, 0, 0, 0))
                    info.create_system = 3
                    info.external_attr = 0o100644 << 16
                    info.compress_type = zipfile.ZIP_DEFLATED
                    info._compresslevel = 9
                    remaining, sha = size, hashlib.sha256()
                    with out.open(info, 'w', force_zip64=True) as writer:
                        while remaining:
                            chunk = process.stdout.read(min(remaining, 1048576))
                            if not chunk:
                                raise ValueError('truncated source stream')
                            sha.update(chunk)
                            writer.write(chunk)
                            remaining -= len(chunk)
                    hashes[name] = sha.hexdigest()
            if process.stdout.read(1) or process.wait(timeout=120):
                raise ValueError('unexpected data or 7z extraction failure')
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
            process.stdout.close()
        with zipfile.ZipFile(archive_zip) as out:
            if set(out.namelist()) != {'python_pkgs/' + name for name in hashes}:
                raise ValueError('generated ZIP member set mismatch')
            for name, expected in hashes.items():
                with out.open('python_pkgs/' + name) as f:
                    if hashlib.file_digest(f, 'sha256').hexdigest() != expected:
                        raise ValueError('generated ZIP member hash mismatch')
        files = [('verify/assets/python_pkgs.zip', archive_zip),
                 ('verify/assets/reference.csv', None), ('oracle/assets/submission.csv', None)]
        for rel, source in files:
            target = destination / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            if source is None:
                with target.open('xb') as output:
                    output.write(reference)
            else:
                # The temporary file lives under destination, so a hard link
                # is same-filesystem and atomically refuses an existing path.
                os.link(source, target)
            target.chmod(0o644)
            print(f'{rel} {target.stat().st_size} {digest_file(target)}')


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
