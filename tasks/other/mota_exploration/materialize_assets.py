"""Rebuild the two Mota asset trees from the pinned protected reference.

Set ALE_MOTA_REFERENCE_ARCHIVE to the original reference.7z and
ALE_REFERENCE_ARCHIVE_PASSWORD to its password. Never pass passwords as CLI
arguments. Requires py7zr; refuses to replace existing task assets.
"""

import hashlib
import os
import shutil
import tempfile
from pathlib import Path

import py7zr

ARCHIVE_SHA256 = '2f641afc208ec640b939549de1a932d91c950f6eab455a578be733dab41f88c4'
REFERENCES = {
    '1.png': '5ca6e5b2831dca6b02b4d8e4c2f26eabefd090fb741080adb4f1bd2a487e1660',
    '2.png': '9f753ffd522eda0b21f9a2db49cbd5390c17802faaeffa0ae630d7da0d16a904',
    '3.png': 'ea9577cba606b71bade2b25678240e74f8c5c58803216522832b09d82fe4a80e',
}


def digest(path):
    sha = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            sha.update(block)
    return sha.hexdigest()


def main():
    task = Path(__file__).resolve().parent
    archive = Path(os.environ['ALE_MOTA_REFERENCE_ARCHIVE']).resolve(strict=True)
    password = os.environ.get('ALE_REFERENCE_ARCHIVE_PASSWORD')
    if not password:
        raise ValueError('ALE_REFERENCE_ARCHIVE_PASSWORD is required')
    roots = [task / stage / 'assets' for stage in ('verify', 'oracle')]
    if any(path.exists() for path in roots):
        raise FileExistsError('Refusing to overwrite existing task assets')
    if digest(archive) != ARCHIVE_SHA256:
        raise ValueError('Reference archive SHA-256 mismatch')
    with tempfile.TemporaryDirectory(prefix='.mota-assets-', dir=task) as tmp:
        staging = Path(tmp)
        source = staging / 'reference'
        with py7zr.SevenZipFile(archive, password=password) as item:
            members = item.list()
            if (len(members) != len(REFERENCES)
                    or {m.filename for m in members} != set(REFERENCES)
                    or any(m.is_directory or not m.is_file for m in members)):
                raise ValueError('Unexpected reference archive members')
            item.extractall(path=source)
        for name, expected in REFERENCES.items():
            if digest(source / name) != expected:
                raise ValueError(f'Reference SHA-256 mismatch: {name}')
        for stage in ('verify', 'oracle'):
            shutil.copytree(source, staging / stage / 'assets/reference')
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == '__main__':
    main()
