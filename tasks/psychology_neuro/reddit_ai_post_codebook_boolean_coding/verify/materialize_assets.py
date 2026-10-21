#!/usr/bin/env python3
"""Restore the Reddit verifier and oracle workbooks from the v1.1 archive."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess

ARCHIVE_SHA = '77b7b50a58b5398140a6c533063ac5627777187b47dbff93c310c8b7e9c0b5fe'
WORKBOOK_SHA = '7504f44b49d4fe1c29ebc373753a38c85e4fdb9f3292929603fac2a26da93fb6'
NAME = 'ai_addiction_human_annotations_n95.xlsx'


def materialize(task, archive, binary, password):
    destinations = [task / stage / 'assets' / NAME for stage in ('verify', 'oracle')]
    for dest in destinations:
        if dest.exists() or dest.is_symlink():
            raise FileExistsError(dest)
    if not password or '\n' in password or '\r' in password:
        raise ValueError('a single-line reference archive password is required')
    with archive.open('rb') as source:
        if hashlib.file_digest(source, 'sha256').hexdigest() != ARCHIVE_SHA:
            raise ValueError('reference archive mismatch')
    data = subprocess.run(
        [binary, 'x', '-so', '-bd', '-bso0', '-bsp0', '-mmt=1', str(archive), NAME],
        input=(password + '\n').encode(), capture_output=True, check=True,
    ).stdout
    if hashlib.sha256(data).hexdigest() != WORKBOOK_SHA:
        raise ValueError('reference workbook mismatch')
    for dest in destinations:
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open('xb') as output:
            output.write(data)
        dest.chmod(0o644)
        print(dest, len(data), WORKBOOK_SHA)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--task-dir', type=Path, required=True)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--7z', dest='binary', default='7z')
    args = parser.parse_args()
    materialize(args.task_dir.resolve(), args.archive.resolve(), args.binary,
                os.environ.get('ALE_REFERENCE_ARCHIVE_PASSWORD'))


if __name__ == '__main__':
    main()
