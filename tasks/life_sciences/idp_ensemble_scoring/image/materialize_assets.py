"""Rebuild released IDP inputs and separate private references for ALE.

The public inputs contain tens of thousands of files, so a checksum-verified
persistent cache permits interrupted downloads or copies to resume. No private
reference is stored in that cache or in the solver image.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import stat
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath

import py7zr

BUCKET = 'ale-data-public'
PREFIX = 'v1.1/life_sciences/idp_ensemble_scoring/default/'
MAMBA = 'https://github.com/mamba-org/micromamba-releases/releases/download/2.5.0-2/micromamba-linux-64'
CHUNK = 1024 * 1024


def sha256(path: Path) -> str:
    result = hashlib.sha256()
    with path.open('rb') as source:
        for block in iter(lambda: source.read(CHUNK), b''):
            result.update(block)
    return result.hexdigest()


def safe_relative(name: str) -> PurePosixPath:
    path = PurePosixPath(name)
    if (not name or not path.parts or path.is_absolute() or name != path.as_posix()
            or any(part in ('.', '..') for part in path.parts) or '\\' in name):
        raise ValueError('Unexpected release object path')
    return path


class GoogleStorage:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._token = ''
        self._expires = 0.0

    def token(self, force: bool = False) -> str:
        with self._lock:
            if force or time.monotonic() >= self._expires:
                result = subprocess.run(['gcloud', 'auth', 'print-access-token'],
                                        check=True, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, text=True)
                self._token = result.stdout.strip()
                if not self._token:
                    raise ValueError('gcloud returned an empty access token')
                self._expires = time.monotonic() + 45 * 60
            return self._token

    def open(self, url: str):
        for attempt in range(4):
            request = urllib.request.Request(url, headers={'Authorization': 'Bearer ' + self.token()})
            try:
                return urllib.request.urlopen(request, timeout=120)
            except urllib.error.HTTPError as exc:
                if exc.code == 401 and attempt == 0:
                    self.token(force=True)
                elif exc.code not in (429, 500, 502, 503, 504) or attempt == 3:
                    raise
                time.sleep(2 ** attempt)
            except urllib.error.URLError:
                if attempt == 3:
                    raise
                time.sleep(2 ** attempt)
        raise RuntimeError('Unreachable download retry state')

    def inventory(self) -> list[dict]:
        objects, page = [], None
        while True:
            params = {'prefix': PREFIX + 'input/', 'maxResults': '1000',
                      'fields': 'nextPageToken,items(name,size,md5Hash,crc32c,generation)'}
            if page:
                params['pageToken'] = page
            url = f'https://storage.googleapis.com/storage/v1/b/{BUCKET}/o?' + urllib.parse.urlencode(params)
            with self.open(url) as response:
                result = json.load(response)
            objects.extend(result.get('items', []))
            page = result.get('nextPageToken')
            if not page:
                return objects

    def download(self, name: str, generation: str):
        query = urllib.parse.urlencode({'generation': generation, 'alt': 'media'})
        encoded = urllib.parse.quote(name, safe='')
        return self.open(f'https://storage.googleapis.com/download/storage/v1/b/{BUCKET}/o/{encoded}?{query}')


def inventory_rows(objects: list[dict]) -> list[list]:
    prefix = PREFIX + 'input/'
    rows = []
    names = set()
    for item in objects:
        name = item['name']
        if not name.startswith(prefix):
            raise ValueError('Object escaped the release input prefix')
        relative = str(safe_relative(name[len(prefix):]))
        if relative in names:
            raise ValueError('Duplicate input object')
        names.add(relative)
        generation = item['generation']
        if not generation.isdecimal() or int(item['size']) < 0:
            raise ValueError('Invalid input object metadata')
        if len(base64.b64decode(item['md5Hash'], validate=True)) != 16:
            raise ValueError('Invalid input MD5')
        if len(base64.b64decode(item['crc32c'], validate=True)) != 4:
            raise ValueError('Invalid input CRC32C')
        rows.append([relative, int(item['size']), generation, item['md5Hash'], item['crc32c']])
    return sorted(rows)


def inventory_hash(rows: list[list]) -> str:
    data = json.dumps(rows, ensure_ascii=True, separators=(',', ':')).encode()
    return hashlib.sha256(data).hexdigest()


def matches(path: Path, size: int, expected: str) -> bool:
    if not path.is_file() or path.is_symlink() or path.stat().st_size != size:
        return False
    digest = hashlib.md5(usedforsecurity=False)
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(CHUNK), b''):
            digest.update(block)
    return base64.b64encode(digest.digest()).decode() == expected


def fill_cache(row: list, cache: Path, local: Path | None, cloud: GoogleStorage) -> Path:
    name, size, generation, md5, _crc32c = row
    relative = safe_relative(name)
    destination = cache.joinpath(*relative.parts)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if not destination.parent.resolve().is_relative_to(cache):
        raise ValueError('Cache path escapes its root')
    if destination.exists() or destination.is_symlink():
        if not matches(destination, size, md5) or stat.S_IMODE(destination.stat().st_mode) != 0o644:
            raise ValueError(f'Invalid existing IDP cache entry: {name}')
        return destination

    source_path = local.joinpath(*relative.parts) if local else None
    if source_path and source_path.exists():
        if source_path.is_symlink() or not source_path.resolve().is_relative_to(local):
            raise ValueError(f'Local input escapes its source root: {name}')
        before = source_path.stat()
        stream = source_path.open('rb')
    else:
        before = None
        stream = cloud.download(PREFIX + 'input/' + name, generation)

    fd, temporary = tempfile.mkstemp(prefix='.idp-part-', dir=destination.parent)
    temporary = Path(temporary)
    try:
        digest, count = hashlib.md5(usedforsecurity=False), 0
        with stream, os.fdopen(fd, 'wb') as output:
            for block in iter(lambda: stream.read(CHUNK), b''):
                output.write(block)
                digest.update(block)
                count += len(block)
        if source_path and before:
            after = source_path.stat()
            if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
                raise ValueError(f'Local input changed while copying: {name}')
        if count != size or base64.b64encode(digest.digest()).decode() != md5:
            raise ValueError(f'Input size or checksum mismatch: {name}')
        temporary.chmod(0o644)
        try:
            os.link(temporary, destination)
        except FileExistsError:
            if not matches(destination, size, md5):
                raise ValueError(f'Conflicting cache entry: {name}')
    finally:
        temporary.unlink(missing_ok=True)
    return destination


def stage_input(row: list, cache: Path, local: Path | None, cloud: GoogleStorage, root: Path) -> None:
    source = fill_cache(row, cache, local, cloud)
    destination = root.joinpath(*safe_relative(row[0]).parts)
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(source, destination)
    except OSError:
        shutil.copyfile(source, destination)
        if not matches(destination, row[1], row[3]):
            raise ValueError(f'Copied input failed verification: {row[0]}')
        destination.chmod(0o644)


def main() -> None:
    image = Path(__file__).resolve().parent
    task = image.parent
    manifest = json.loads((image / 'asset-sources.json').read_text())
    if (manifest.get('version') != 1 or manifest.get('bucket') != BUCKET
            or manifest.get('release_prefix') != PREFIX or manifest.get('micromamba_url') != MAMBA):
        raise ValueError('Unexpected release manifest')
    roots = [task / stage / 'assets' for stage in ('image', 'verify', 'oracle')]
    if any(root.exists() or root.is_symlink() for root in roots):
        raise FileExistsError('Refusing to overwrite existing task assets')
    password = os.environ.get('ALE_REFERENCE_ARCHIVE_PASSWORD')
    if not password:
        raise ValueError('ALE_REFERENCE_ARCHIVE_PASSWORD is required')
    workers = int(os.environ.get('ALE_V11_IDP_WORKERS', '2'))
    if not 1 <= workers <= 8:
        raise ValueError('ALE_V11_IDP_WORKERS must be between 1 and 8')
    local_setting = os.environ.get('ALE_V11_IDP_INPUT_DIR')
    local = Path(local_setting).resolve(strict=True) if local_setting else None
    if local and not local.is_dir():
        raise ValueError('Local IDP input cache is not a directory')
    cache_base = os.environ.get('ALE_V11_IDP_CACHE_DIR')
    default_base = Path(os.environ.get('ALE_CACHE_DIR', str(Path.home() / '.cache' / 'ale')))
    cache = (Path(cache_base) if cache_base else default_base / ('v11-idp-' + manifest['input_inventory_sha256'][:16]))
    cache.mkdir(parents=True, exist_ok=True, mode=0o700)
    cache = cache.resolve(strict=True)
    cloud = GoogleStorage()
    rows = inventory_rows(cloud.inventory())
    if len(rows) != manifest['input_count'] or inventory_hash(rows) != manifest['input_inventory_sha256']:
        raise ValueError('Published input inventory differs from the pinned release')
    print(f'Pinned release inventory verified: {len(rows)} input objects', flush=True)

    with tempfile.TemporaryDirectory(prefix='ale-idp-assets-', dir=task) as directory:
        staging = Path(directory)
        archive = staging / 'reference.7z'
        with archive.open('wb') as output:
            subprocess.run(['gcloud', 'storage', 'cat', f'gs://{BUCKET}/{PREFIX}reference.7z'],
                           check=True, stdout=output)
        if sha256(archive) != manifest['reference_archive_sha256']:
            raise ValueError('Reference archive SHA-256 mismatch')
        reference = staging / 'verify/assets'
        reference.mkdir(parents=True, mode=0o700)
        with py7zr.SevenZipFile(archive, mode='r', password=password) as z:
            if sorted(z.getnames()) != sorted(manifest['reference_members']):
                raise ValueError('Unexpected reference archive members')
            z.extractall(path=reference)
        for name, expected in manifest['reference_members'].items():
            path = reference / str(safe_relative(name))
            if not path.is_file() or path.is_symlink() or sha256(path) != expected:
                raise ValueError(f'Reference member mismatch: {name}')
            path.chmod(0o600)
        oracle = staging / 'oracle/assets'
        oracle.mkdir(parents=True, mode=0o700)
        shutil.copyfile(reference / 'Expected_Final_Output.csv', oracle / 'Final_Output.csv')
        (oracle / 'Final_Output.csv').chmod(0o600)
        runtime = staging / 'image/assets/runtime'
        runtime.mkdir(parents=True)
        binary = runtime / 'micromamba'
        local_binary = os.environ.get('ALE_V11_IDP_MICROMAMBA')
        if local_binary:
            shutil.copyfile(local_binary, binary)
        else:
            with urllib.request.urlopen(MAMBA, timeout=120) as response, binary.open('wb') as output:
                shutil.copyfileobj(response, output)
        if sha256(binary) != manifest['micromamba_sha256']:
            raise ValueError('Micromamba SHA-256 mismatch')
        binary.chmod(0o755)
        inputs = staging / 'image/assets/input'
        inputs.mkdir(parents=True)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for offset in range(0, len(rows), 128):
                batch = rows[offset:offset + 128]
                for _ in pool.map(lambda item: stage_input(item, cache, local, cloud, inputs), batch):
                    pass
                print(f'Verified inputs: {offset + len(batch)}/{len(rows)}', flush=True)
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == '__main__':
    main()
