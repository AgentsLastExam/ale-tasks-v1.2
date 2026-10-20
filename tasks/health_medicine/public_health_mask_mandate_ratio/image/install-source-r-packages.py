"""Install the mask task's pinned R sources in dependency order."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


def install(lock_path: Path, source_root: Path, recommended_root: Path, site: Path) -> None:
    lock = json.loads(lock_path.read_text())
    packages = lock['packages']
    if lock.get('version') != 1 or len(packages) != 31:
        raise ValueError('unexpected R package lock')
    site.mkdir(parents=True, exist_ok=True)
    installed = set()
    for item in packages:
        name, version, expected = item['name'], item['version'], item['sha256']
        dependencies = item.get('dependencies')
        if (not re.fullmatch(r'[A-Za-z][A-Za-z0-9.]*', name)
                or not re.fullmatch(r'[0-9][A-Za-z0-9.\-]*', version)
                or not re.fullmatch(r'[0-9a-f]{64}', expected)
                or item['library'] not in {'site', 'recommended'} or name in installed
                or not isinstance(dependencies, list)
                or any(dep not in installed for dep in dependencies)):
            raise ValueError('invalid R package identity or dependency order')
        archive = source_root / f'{name}_{version}.tar.gz'
        h = hashlib.sha256()
        with archive.open('rb') as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                h.update(block)
        if h.hexdigest() != expected:
            raise ValueError(f'R package SHA-256 mismatch: {name}')
        env = None
        if name == 'spatial':
            if version != '7.3-15':
                raise ValueError('unexpected spatial version')
            # This pinned release used legacy R typedefs removed from R 4.5 headers.
            # Their original definitions are double and int, respectively.
            env = dict(os.environ, PKG_CPPFLAGS='-DSfloat=double -DSint=int')
        subprocess.run(['R', 'CMD', 'INSTALL', '--no-multiarch', f'--library={site}', str(archive)], check=True, env=env)
        installed.add(name)

    check = (
        'p <- jsonlite::fromJSON(commandArgs(trailingOnly=TRUE)[1])$packages; '
        'for (i in seq_len(nrow(p))) { '
        'actual <- packageDescription(p$name[i], fields="Version"); '
        'if (!identical(actual, p$version[i])) stop(p$name[i], ": ", actual) }'
    )
    subprocess.run(['Rscript', '--vanilla', '-e', check, str(lock_path)], check=True)
    recommended_root.mkdir(parents=True, exist_ok=True)
    for item in packages:
        if item['library'] == 'recommended':
            shutil.move(str(site / item['name']), str(recommended_root / item['name']))


if __name__ == '__main__':
    if len(sys.argv) != 4:
        raise ValueError('expected lock, source directory, and recommended output directory')
    install(*map(Path, sys.argv[1:4]), site=Path('/usr/local/lib/R/site-library'))
