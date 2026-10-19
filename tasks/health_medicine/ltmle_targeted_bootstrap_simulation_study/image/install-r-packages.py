"""Install the exact release package versions in dependency order."""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

lock, root = Path(sys.argv[1]), Path(sys.argv[2])
packages = json.loads(lock.read_text())['packages']
if len(sys.argv) == 3:
    first, last = 0, len(packages)
elif len(sys.argv) == 5:
    first, last = map(int, sys.argv[3:5])
    if not 0 <= first < last <= len(packages):
        raise ValueError('invalid package range')
else:
    raise ValueError('expected lock, source directory, and optional package range')
for item in packages[first:last]:
    name, version = item['name'], item['version']
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9.]*', name) or not re.fullmatch(r'[0-9][A-Za-z0-9.\-]*', version):
        raise ValueError('invalid R package identity')
    archive = root / f'{name}_{version}.tar.gz'
    if hashlib.sha256(archive.read_bytes()).hexdigest() != item['sha256']:
        raise ValueError(f'SHA-256 mismatch for {name}')
    subprocess.run(['/opt/R/4.3.2/bin/R', 'CMD', 'INSTALL', '--no-multiarch', '--library=/opt/R/4.3.2/lib/R/library', str(archive)], check=True)
