"""Reconstruct the Chisel release inputs and pinned offline tool dependencies."""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath


RELEASE = 'gs://ale-data-public/v1.1/engineering/chisel_verilog_alignment_seq_1/base/'
MAVEN = 'https://repo.maven.apache.org/maven2/'
CHUNK = 1024 * 1024


def digest(path: Path, algorithm: str = 'sha256') -> str:
    result = hashlib.new(algorithm)
    with path.open('rb') as source:
        for block in iter(lambda: source.read(CHUNK), b''):
            result.update(block)
    return result.hexdigest()


def relative(name: str) -> PurePosixPath:
    path = PurePosixPath(name)
    if not path.parts or path.is_absolute() or name != path.as_posix() or '..' in path.parts or '\\' in name:
        raise ValueError('Unsafe asset path')
    return path


def check_hash(expected: str) -> None:
    if not re.fullmatch(r'[0-9a-f]{64}', expected):
        raise ValueError('Invalid SHA-256')


def public_cache(url: str, expected: str, size: int, cache: Path) -> Path:
    """Cache by SHA-256; interrupted HTTP downloads can resume safely."""
    allowed = (MAVEN, 'https://github.com/llvm/circt/releases/download/firtool-1.138.0/',
               'https://github.com/YosysHQ/oss-cad-suite-build/releases/download/2026-04-22/',
               'https://github.com/sbt/sbt/releases/download/v1.9.9/',
               'https://snapshot.ubuntu.com/ubuntu/20260416T000000Z/pool/universe/o/openjdk-17/')
    if not url.startswith(allowed):
        raise ValueError('Unexpected runtime source')
    check_hash(expected)
    if not isinstance(size, int) or size < 0:
        raise ValueError('Invalid runtime size')
    final, partial, lock_path = cache / expected, cache / (expected + '.part'), cache / (expected + '.lock')
    if final.is_symlink() or partial.is_symlink() or lock_path.is_symlink():
        raise ValueError('Refusing a symlink in the package cache')
    with lock_path.open('a+b') as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        if final.exists():
            if not final.is_file() or final.stat().st_size != size or digest(final) != expected:
                raise ValueError('Corrupt existing package cache entry')
            return final
        if partial.exists() and partial.stat().st_size == size:
            if digest(partial) == expected:
                partial.chmod(0o644)
                os.replace(partial, final)
                return final
            partial.unlink()
        offset = partial.stat().st_size if partial.exists() else 0
        if offset > size:
            raise ValueError('Partial package is larger than the expected source')
        headers = {'Range': f'bytes={offset}-'} if offset else {}
        request = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(request, timeout=180) as response:
            if offset and response.status == 206:
                if not response.headers.get('Content-Range', '').startswith(f'bytes {offset}-'):
                    raise ValueError('Unexpected HTTP range response')
                mode = 'ab'
            elif response.status == 200:
                mode = 'wb'
            else:
                raise ValueError('Unexpected HTTP response for runtime asset')
            with partial.open(mode) as destination:
                shutil.copyfileobj(response, destination, CHUNK)
        if partial.stat().st_size != size or digest(partial) != expected:
            partial.unlink(missing_ok=True)
            raise ValueError('Runtime package size or SHA-256 mismatch')
        partial.chmod(0o644)
        os.replace(partial, final)
        return final


def place(source: Path, destination: Path, expected: str) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(source, destination)
    except OSError:
        shutil.copyfile(source, destination)
        if digest(destination) != expected:
            raise ValueError('Copied asset failed checksum verification')
        destination.chmod(0o644)


def release_file(source: str, destination: Path, expected: str) -> None:
    check_hash(expected)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open('wb') as output:
        subprocess.run(['gcloud', 'storage', 'cat', source], check=True, stdout=output)
    if digest(destination) != expected:
        raise ValueError('Release asset SHA-256 mismatch')


def materialize_public_runtime(image: Path, image_assets: Path, cache: Path, workers: int) -> None:
    """Download the locked public toolchain and Maven closure into an image build."""
    manifest = json.loads((image / 'asset-sources.json').read_text())
    boot = json.loads((image / 'sbt-boot.lock.json').read_text())
    coursier = json.loads((image / 'coursier-inventory.json').read_text())
    if manifest.get('version') != 1 or manifest.get('release') != RELEASE:
        raise ValueError('Unexpected task release')
    if boot.get('version') != 1 or len(boot['files']) != 88 or len(coursier) != 168:
        raise ValueError('Unexpected offline Maven dependency lock')
    if not 1 <= workers <= 8:
        raise ValueError('Workers must be between 1 and 8')
    cache.mkdir(parents=True, exist_ok=True, mode=0o700)
    cache = cache.resolve(strict=True)
    tasks = []
    for item in manifest['runtime']:
        name = relative(item['file'])
        if len(name.parts) != 1:
            raise ValueError('Unexpected runtime archive path')
        tasks.append((item['url'], item['sha256'], item['size'], image_assets / 'runtime' / str(name)))
    for item in boot['files']:
        name = relative(item['path'])
        if name.parts[0] != 'boot' or not item['url'].startswith(MAVEN):
            raise ValueError('Unexpected sbt boot package')
        tasks.append((item['url'], item['sha256'], item['size'], image_assets / 'sbt' / str(name)))
    coursier_root = image_assets / 'coursier/coursier/v1/https/repo1.maven.org/maven2'
    for item in coursier:
        name = relative(item['path'])
        tasks.append((MAVEN + str(name), item['sha256'], item['size'], coursier_root / str(name)))
    if len({str(task[3]) for task in tasks}) != len(tasks):
        raise ValueError('Duplicate output runtime file')
    def fetch(item):
        url, expected, size, destination = item
        place(public_cache(url, expected, size, cache), destination, expected)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for offset in range(0, len(tasks), 64):
            batch = tasks[offset:offset + 64]
            for _ in pool.map(fetch, batch):
                pass
            print(f'Verified runtime packages: {offset + len(batch)}/{len(tasks)}', flush=True)
    for item in coursier:
        target = coursier_root.joinpath(*relative(item['path']).parts)
        if not re.fullmatch(r'[0-9a-f]{32}', item['md5']) or not re.fullmatch(r'[0-9a-f]{40}', item['sha1']):
            raise ValueError('Invalid Coursier marker hash')
        markers = {'.'+target.name+'.checked': b'',
                   '.'+target.name+'__md5': item['md5'].encode(),
                   '.'+target.name+'__sha1': item['sha1'].encode(),
                   '.'+target.name+'__sha1.computed': bytes.fromhex(item['sha1'])}
        for name, content in markers.items():
            marker = target.parent / name
            marker.write_bytes(content)
            marker.chmod(0o644)


def main() -> None:
    image = Path(__file__).resolve().parent
    task = image.parent
    manifest = json.loads((image / 'asset-sources.json').read_text())
    if manifest.get('version') != 1 or manifest.get('release') != RELEASE:
        raise ValueError('Unexpected task release')
    roots = [task / stage / 'assets' for stage in ('image', 'verify', 'oracle')]
    if any(root.exists() or root.is_symlink() for root in roots):
        raise FileExistsError('Refusing to overwrite existing task assets')
    password = os.environ.get('ALE_REFERENCE_ARCHIVE_PASSWORD')
    if not password:
        raise ValueError('ALE_REFERENCE_ARCHIVE_PASSWORD is required')
    workers = int(os.environ.get('ALE_V11_CHISEL_WORKERS', '2'))
    if not 1 <= workers <= 8:
        raise ValueError('ALE_V11_CHISEL_WORKERS must be between 1 and 8')
    cache_setting = os.environ.get('ALE_V11_CHISEL_CACHE_DIR')
    cache_base = Path(os.environ.get('ALE_CACHE_DIR', str(Path.home() / '.cache' / 'ale')))
    cache = (Path(cache_setting) if cache_setting else cache_base / 'v11-chisel-packages')
    cache.mkdir(parents=True, exist_ok=True, mode=0o700)
    cache = cache.resolve(strict=True)
    boot = json.loads((image / 'sbt-boot.lock.json').read_text())
    coursier = json.loads((image / 'coursier-inventory.json').read_text())
    if boot.get('version') != 1 or len(boot['files']) != 88 or len(coursier) != 168:
        raise ValueError('Unexpected offline Maven dependency lock')

    with tempfile.TemporaryDirectory(prefix='ale-chisel-assets-', dir=task) as directory:
        staging = Path(directory)
        image_assets = staging / 'image/assets'
        for name, sha in manifest['files'].items():
            path = relative(name)
            if path.parts[0] not in ('input', 'software'):
                raise ValueError('Unexpected task data path')
            release_file(RELEASE + name, image_assets.joinpath(*path.parts), sha)
        archive = staging / 'reference.7z'
        release_file(RELEASE + 'reference.7z', archive, manifest['reference_archive_sha256'])
        reference = staging / 'verify/assets'
        reference.mkdir(parents=True, mode=0o700)
        import py7zr
        with py7zr.SevenZipFile(archive, mode='r', password=password) as z:
            if sorted(z.getnames()) != sorted(manifest['reference_members']):
                raise ValueError('Unexpected reference archive contents')
            z.extractall(path=reference)
        for name, expected in manifest['reference_members'].items():
            path = reference.joinpath(*relative(name).parts)
            if path.is_symlink() or not path.is_file() or digest(path) != expected:
                raise ValueError('Private reference SHA-256 mismatch')
            path.chmod(0o600)
        oracle = staging / 'oracle/assets'
        oracle.mkdir(parents=True, mode=0o700)
        shutil.copyfile(reference / 'answer.json', oracle / 'answer.json')
        (oracle / 'answer.json').chmod(0o600)

        materialize_public_runtime(image, image_assets, cache, workers)
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == '__main__':
    import sys
    if len(sys.argv) == 1:
        main()
    elif len(sys.argv) == 4 and sys.argv[1] == '--runtime-only':
        destination, cache = Path(sys.argv[2]), Path(sys.argv[3])
        destination.mkdir(parents=True, exist_ok=False)
        materialize_public_runtime(Path(__file__).resolve().parent, destination, cache,
                                   int(os.environ.get('ALE_V11_CHISEL_WORKERS', '2')))
    else:
        raise SystemExit('Usage: materialize_assets.py [--runtime-only DESTINATION CACHE]')
