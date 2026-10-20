#!/usr/bin/env python3
"""Reconstruct QM9 task assets from the pinned release and official wheels."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import zipfile

REVISION = 'c53bb8d57a8cb456db207377a9901bcefb364ec1'
TASK = 'tasks/physical_sciences/qm9_mmff94_forcefield_survey_1'
ARCHIVE_SHA = '0672086c781050497f702c086c10004ee7e6f14d9c3d46738ea34d43b08748bb'
INPUTS = {
    'uncharacterized_ids.json': '5f6f09b3697899f57f29e9932d75c14b96bac9d00037a1e9c3e260d21f5e4591',
    'survey_protocol.json': 'd91829301cad092e447f29337370d1e45b51e8990b48cdf331d6f25e62909013',
}
REFERENCE = {
    'force_field_failures.csv': '501724dbebeccd0fef6bc6fb6e1be85fc65058f26afd50f63195276c24d66564',
    'phase2_classified.csv': 'ef6113ad352800471f2e503544d68d739f83c8055d1f1680e9ac8247de253977',
    'phase3_scaffold_analysis.json': '94c767c6d76bd7e14741d31abf1249989601e9144e997d770fae770a4b4d3c34',
    'phase4_pes_results.json': '88cd22969b2810abe570dc52424709448136b953559ea8170dc2dfc072fe0e4f',
    'phase5_final_report.json': 'c9dc66336188e6fef2a042cd18ef9de222d40ab2d784c3f7718c807eed5020f6',
    'pes_scan_rank1.png': '1b09a2ed173bbdcd04bb09c27697a809b234b6f44892c859ee7a2a84e5e05e60',
    'pes_scan_rank2.png': '0f2bee20e03c6b9398dadd9ce1d1cf701597970ef74b8d0ea2111d89111bc08e',
    'pes_scan_rank3.png': '6ca9fbe6dc5dbfb4e9ca58f0642a3e46cdc179343068512bb6ec82b5b8c06281',
    'pes_scan_rank4.png': '67edefed4e10a291428f7dde3d607f9272f73aa195e28bfd938a972366dcc304',
    'pes_scan_rank5.png': 'a7341366c25fd2cd0da4f2d0ff7ef30a7744867d72f75793097e04ada9876dd5',
}


def digest(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def runtime(cache, output):
    sources = json.loads(Path(__file__).with_name('runtime_sources.json').read_text())
    seen = set()
    with zipfile.ZipFile(output, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as target:
        for filename, (expected, _) in sorted(sources.items()):
            if Path(filename).name != filename or digest(cache / filename) != expected:
                raise ValueError(f'wheel mismatch: {filename}')
            with zipfile.ZipFile(cache / filename) as wheel:
                for member in sorted(wheel.infolist(), key=lambda item: item.filename):
                    if member.is_dir():
                        continue
                    name = member.filename
                    parts = name.split('/')
                    if (not name or name.startswith('/') or '\\' in name or ':' in name or
                            any(p in ('', '.', '..') or p.endswith((' ', '.')) or p.endswith('.data')
                                for p in parts) or
                            stat.S_IFMT(member.external_attr >> 16) not in (0, stat.S_IFREG) or
                            name.casefold() in seen):
                        raise ValueError(f'unsafe or duplicate wheel member: {name}')
                    seen.add(name.casefold())
                    info = zipfile.ZipInfo('python_pkgs/' + name, (1980, 1, 1, 0, 0, 0))
                    info.create_system = 3
                    info.external_attr = (stat.S_IFREG | 0o644) << 16
                    info.compress_type = zipfile.ZIP_DEFLATED
                    with wheel.open(member) as source, target.open(info, 'w', force_zip64=True) as dest:
                        shutil.copyfileobj(source, dest, 1024 * 1024)
    if len(seen) != 1962:
        raise ValueError('unexpected runtime member count')


def materialize(task, source_repo, archive, cache, binary, password):
    paths = ([f'setup/assets/{name}' for name in INPUTS] +
             [f'{stage}/assets/{name}' for stage in ('verify', 'oracle') for name in REFERENCE] +
             ['verify/assets/python_pkgs.zip'])
    for name in paths:
        dest = task / name
        if dest.exists() or dest.is_symlink():
            raise FileExistsError(dest)
    if digest(archive) != ARCHIVE_SHA:
        raise ValueError('reference archive mismatch')
    if not password or '\n' in password or '\r' in password:
        raise ValueError('a single-line reference archive password is required')
    with tempfile.TemporaryDirectory(prefix='.qm9-assets-', dir=task) as directory:
        stage = Path(directory)
        for name, expected in INPUTS.items():
            data = subprocess.check_output(['git', '-C', str(source_repo), 'show',
                                            f'{REVISION}:{TASK}/assets/{name}'])
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError(f'input mismatch: {name}')
            (stage / name).write_bytes(data)
        for name, expected in REFERENCE.items():
            data = subprocess.run([binary, 'x', '-so', '-bd', '-bso0', '-bsp0', '-mmt=1',
                                   str(archive), name], input=(password + '\n').encode(),
                                  capture_output=True, check=True).stdout
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError(f'reference mismatch: {name}')
            (stage / name).write_bytes(data)
        runtime(cache, stage / 'python_pkgs.zip')
        for name in paths:
            dest = task / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            # Give verifier and oracle independent files and never overwrite a destination.
            with (stage / Path(name).name).open('rb') as source, dest.open('xb') as output:
                shutil.copyfileobj(source, output, 1024 * 1024)
            dest.chmod(0o644)
            print(name, dest.stat().st_size, digest(dest))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--task-dir', type=Path, required=True)
    parser.add_argument('--source-repo', type=Path, required=True)
    parser.add_argument('--reference-archive', type=Path, required=True)
    parser.add_argument('--wheel-cache', type=Path, required=True)
    parser.add_argument('--7z', dest='binary', default='7z')
    args = parser.parse_args()
    materialize(args.task_dir.resolve(), args.source_repo.resolve(), args.reference_archive.resolve(),
                args.wheel_cache.resolve(), args.binary, os.environ.get('ALE_REFERENCE_ARCHIVE_PASSWORD'))


if __name__ == '__main__':
    main()
