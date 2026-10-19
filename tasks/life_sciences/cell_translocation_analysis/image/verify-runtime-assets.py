"""Validate runtime archives before installing them in the task image."""
import hashlib
import json
import re
import sys
from pathlib import Path

lock, directory = Path(sys.argv[1]), Path(sys.argv[2])
packages = json.loads(lock.read_text())['packages']
names = set()
for package in packages:
    filename = package.get('file', package.get('filename'))
    if not filename or Path(filename).name != filename or filename in names:
        raise ValueError('Invalid or duplicate archive name')
    expected = package['sha256']
    if not re.fullmatch(r'[0-9a-f]{64}', expected):
        raise ValueError('Invalid archive hash')
    digest = hashlib.sha256()
    with (directory / filename).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    if digest.hexdigest() != expected:
        raise ValueError(f'Hash mismatch: {filename}')
    names.add(filename)
if {p.name for p in directory.iterdir()} != names:
    raise ValueError('Runtime directory contains unexpected archives')
