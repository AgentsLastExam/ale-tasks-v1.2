"""Stage v1.1 project assets with VM helpers or a draft source rebuild."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath

import py7zr

BUCKET = 'ale-data-public'
PREFIX = 'v1.1/visual_media/project_migration/celeste_symphonic_suite/'
CHUNK = 1024 * 1024


def relative(name: str) -> PurePosixPath:
    path = PurePosixPath(name)
    if (not path.parts or name != path.as_posix() or path.is_absolute()
            or '..' in path.parts or '\\' in name):
        raise ValueError('Invalid asset path')
    return path


def hashes(path: Path) -> tuple[int, str, str]:
    sha = hashlib.sha256()
    md5 = hashlib.md5(usedforsecurity=False)
    size = 0
    with path.open('rb') as source:
        for block in iter(lambda: source.read(CHUNK), b''):
            size += len(block)
            sha.update(block)
            md5.update(block)
    return size, sha.hexdigest(), base64.b64encode(md5.digest()).decode()


def require_inside(root: Path, name: str) -> Path:
    path = root.joinpath(*relative(name).parts)
    if path.is_symlink() or not path.resolve(strict=True).is_relative_to(root) or not path.is_file():
        raise ValueError('Local asset is missing, a symlink, or outside its root')
    return path


class Release:
    def __init__(self):
        self.lock = threading.Lock()
        self.token_value = ''
        self.token_expiry = 0.0

    def token(self, force=False):
        with self.lock:
            if force or time.monotonic() >= self.token_expiry:
                self.token_value = subprocess.check_output(['gcloud', 'auth', 'print-access-token'], text=True).strip()
                if not self.token_value:
                    raise ValueError('gcloud returned an empty access token')
                self.token_expiry = time.monotonic() + 45 * 60
            return self.token_value

    def open(self, name: str, generation: str):
        if not generation.isdecimal():
            raise ValueError('Invalid object generation')
        name = str(relative(name))
        quoted = urllib.parse.quote(PREFIX + name, safe='')
        url = f'https://storage.googleapis.com/download/storage/v1/b/{BUCKET}/o/{quoted}?'
        url += urllib.parse.urlencode({'generation': generation, 'alt': 'media'})
        for attempt in range(4):
            request = urllib.request.Request(url, headers={'Authorization': 'Bearer ' + self.token()})
            try:
                return urllib.request.urlopen(request, timeout=180)
            except urllib.error.HTTPError as error:
                if error.code == 401 and attempt == 0:
                    self.token(force=True)
                elif error.code not in (429, 500, 502, 503, 504) or attempt == 3:
                    raise
                time.sleep(2 ** attempt)
            except urllib.error.URLError:
                if attempt == 3:
                    raise
                time.sleep(2 ** attempt)
        raise RuntimeError('Download retry limit reached')


def copy_verified(source, destination: Path, size: int, sha: str | None, md5: str):
    source_path = source if isinstance(source, Path) else None
    before = source_path.stat() if source_path else None
    stream = source_path.open('rb') if source_path else source
    sha_result, md5_result, written = hashlib.sha256(), hashlib.md5(usedforsecurity=False), 0
    try:
        with stream, destination.open('xb') as output:
            for block in iter(lambda: stream.read(CHUNK), b''):
                output.write(block)
                written += len(block)
                sha_result.update(block)
                md5_result.update(block)
        if before:
            after = source_path.stat()
            if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
                raise ValueError('Local source changed while reading')
        if (written != size or (sha is not None and sha_result.hexdigest() != sha)
                or base64.b64encode(md5_result.digest()).decode() != md5):
            raise ValueError('Asset checksum or size mismatch')
    except BaseException:
        destination.unlink(missing_ok=True)
        raise


def link_or_copy(source: Path, destination: Path):
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(source, destination)
    except OSError:
        shutil.copyfile(source, destination)
        shutil.copymode(source, destination)
        if hashes(source) != hashes(destination):
            destination.unlink(missing_ok=True)
            raise ValueError('Copied asset failed checksum verification')


def stage_source_helpers(image: Path, solver: Path, verifier: Path, lock: dict):
    native_path = image / 'native'
    software_path = solver / 'software'
    if native_path.is_symlink() or software_path.is_symlink():
        raise ValueError('Native source directories must not be symlinks')
    native = native_path.resolve(strict=True)
    software = software_path.resolve(strict=True)
    release = {row['path']: row for row in lock['release_files']}
    sources = {}
    for name in ('rebuild_fluid_source.py', 'rebuild_batch_headers.py', 'export_ready.c', 'with-env'):
        sources[name] = require_inside(native, name)
    for name in ('build_batch_helper.py', 'native_batch_export.cc'):
        source = require_inside(software, name)
        row = release['software/' + name]
        if hashes(source) != (row['size'], row['sha256'], row['md5']):
            raise ValueError('Unexpected batch helper source')
        sources[name] = source
    wrapper = lock['runtime_from_vm']['bin/with-env']
    if hashes(sources['with-env'])[:2] != (wrapper['size'], wrapper['sha256']):
        raise ValueError('Unexpected original environment wrapper')
    for name, source in sources.items():
        expected = hashes(source)
        for destination in (solver / 'source', verifier / 'source'):
            destination.mkdir(parents=True, exist_ok=True)
            target = destination / name
            shutil.copyfile(source, target)
            target.chmod(0o755 if name == 'with-env' else 0o644)
            if hashes(target) != expected:
                raise ValueError('Copied native build source failed checksum verification')


def main():
    image = Path(__file__).resolve().parent
    task = image.parent
    lock = json.loads((image / 'asset-sources.json').read_text())
    if lock['version'] != 1 or lock['bucket'] != BUCKET or lock['prefix'] != PREFIX:
        raise ValueError('Unexpected task source manifest')
    roots = [task / 'image/assets', task / 'verify/assets']
    if any(x.exists() or x.is_symlink() for x in roots):
        raise FileExistsError('Refusing to overwrite existing task assets')
    password = os.environ.get('ALE_REFERENCE_ARCHIVE_PASSWORD')
    if not password:
        raise ValueError('ALE_REFERENCE_ARCHIVE_PASSWORD is required')
    source_setting = os.environ.get('ALE_V11_PROJECT_SOURCE_RUNTIME', '0')
    if source_setting not in ('0', '1'):
        raise ValueError('ALE_V11_PROJECT_SOURCE_RUNTIME must be 0 or 1')
    source_runtime = source_setting == '1'
    runtime = None
    if not source_runtime:
        runtime_setting = os.environ.get('ALE_V11_PROJECT_RUNTIME_DIR')
        if not runtime_setting:
            raise ValueError('ALE_V11_PROJECT_RUNTIME_DIR must point to the v1.1 VM runtime')
        runtime = Path(runtime_setting).resolve(strict=True)
    local_setting = os.environ.get('ALE_V11_PROJECT_RELEASE_DIR')
    local = Path(local_setting).resolve(strict=True) if local_setting else None
    cache_setting = os.environ.get('ALE_V11_PROJECT_CACHE_DIR')
    cache_base = Path(os.environ.get('ALE_CACHE_DIR', str(Path.home() / '.cache/ale')))
    cache = (Path(cache_setting) if cache_setting else cache_base / 'v11-project-inputs')
    cache.mkdir(parents=True, exist_ok=True, mode=0o700)
    cache = cache.resolve(strict=True)
    workers = int(os.environ.get('ALE_V11_PROJECT_WORKERS', '2'))
    if not 1 <= workers <= 8:
        raise ValueError('ALE_V11_PROJECT_WORKERS must be between 1 and 8')
    release, cloud = lock['release_files'], Release()
    if len(release) != 212 or len(lock['runtime_from_vm']) != 6 or len(lock['reference_files']) != 20:
        raise ValueError('Unexpected released asset inventory')
    if len({row['path'] for row in release}) != len(release):
        raise ValueError('Duplicate release asset')

    with tempfile.TemporaryDirectory(prefix='ale-project-assets-', dir=task) as directory:
        temp = Path(directory)
        solver = temp/'image/assets'
        verifier = temp/'verify/assets'
        solver.mkdir(parents=True)
        verifier.mkdir(parents=True, mode=0o700)
        verifier.chmod(0o700)

        def fetch(row):
            name = relative(row['path'])
            if name.parts[0] not in ('input', 'software') or not re.fullmatch(r'[0-9a-f]{64}', row['sha256']):
                raise ValueError('Unexpected release asset entry')
            expected = (row['size'], row['sha256'], row['md5'])
            final = cache/row['sha256']
            if final.is_symlink():
                raise ValueError('Symlink in task input cache')
            if final.exists():
                if hashes(final) != expected:
                    raise ValueError('Corrupt task input cache entry')
            else:
                fd, filename = tempfile.mkstemp(prefix='.project-', dir=cache)
                os.close(fd)
                partial = Path(filename)
                partial.unlink()
                src = require_inside(local, str(name)) if local else cloud.open(str(name), row['generation'])
                copy_verified(src, partial, row['size'], row['sha256'], row['md5'])
                partial.chmod(0o644)
                try:
                    os.link(partial, final)
                except FileExistsError:
                    if final.is_symlink() or hashes(final) != expected:
                        raise ValueError('Concurrent task input cache entry is corrupt')
                finally:
                    partial.unlink(missing_ok=True)
            link_or_copy(final, solver.joinpath(*name.parts))

        with ThreadPoolExecutor(max_workers=workers) as pool:
            for i, _ in enumerate(pool.map(fetch, release), start=1):
                if i % 32 == 0 or i == len(release):
                    print(f'Verified release files: {i}/{len(release)}', flush=True)

        # Reference-derived content stays in verifier assets, never in the solver.
        archive = temp/'reference.7z'
        ref = lock['reference']
        setting = os.environ.get('ALE_V11_PROJECT_REFERENCE_ARCHIVE')
        if setting:
            source = Path(setting)
            if source.is_symlink() or not source.is_file():
                raise ValueError('Invalid local reference archive')
        else:
            source = cloud.open('reference.7z', ref['generation'])
        copy_verified(source, archive, int(ref['size']), None, ref['md5Hash'])
        reference = verifier/'reference'
        reference.mkdir(mode=0o700)
        expected_names = {'stems', *lock['reference_files']}
        with py7zr.SevenZipFile(archive, mode='r', password=password) as compressed:
            names = compressed.getnames()
            if len(names) != len(expected_names) or set(names) != expected_names:
                raise ValueError('Unexpected private reference archive members')
            compressed.extractall(path=reference)
        for name, info in lock['reference_files'].items():
            path = reference.joinpath(*relative(name).parts)
            if path.is_symlink() or not path.is_file():
                raise ValueError('Invalid extracted reference file')
            checksum, size = 0, 0
            with path.open('rb') as stream:
                for block in iter(lambda: stream.read(CHUNK), b''):
                    checksum = zlib.crc32(block, checksum)
                    size += len(block)
            if size != info['size'] or checksum != info['crc32']:
                raise ValueError('Extracted reference checksum or size mismatch')
            path.chmod(0o600)
        (reference/'stems').chmod(0o700)

        if source_runtime:
            stage_source_helpers(image, solver, verifier, lock)
        else:
            for name, info in lock['runtime_from_vm'].items():
                source = require_inside(runtime, name)
                size, sha, _ = hashes(source)
                if size != info['size'] or sha != info['sha256']:
                    raise ValueError('Unexpected VM runtime helper')
                for destination in (solver/'runtime', verifier/'runtime'):
                    target = destination.joinpath(*relative(name).parts)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(source, target)
                    target.chmod(info['mode'])
                    if hashes(target)[:2] != (info['size'], info['sha256']):
                        raise ValueError('Copied VM helper failed checksum verification')
        for row in release:
            name = relative(row['path'])
            if name.parts[0] == 'input':
                link_or_copy(solver.joinpath(*name.parts), verifier/'baseline'/Path(*name.parts[1:]))
        for root in roots:
            os.replace(temp/root.relative_to(task), root)


if __name__ == '__main__':
    main()
