"""Fetch and check public R build sources without adding them to the solver image."""
import hashlib
import http.client
import json
import os
import shutil
import tarfile
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath

INITIAL_HOSTS = {'github.com'}
REDIRECT_HOSTS = INITIAL_HOSTS | {'release-assets.githubusercontent.com'}
MAX_BYTES = 512 * 1024 * 1024


def check_url(url, redirect=False):
    parts = urllib.parse.urlsplit(url)
    allowed = REDIRECT_HOSTS if redirect else INITIAL_HOSTS
    if (parts.scheme != 'https' or parts.hostname not in allowed or parts.username or parts.password
            or parts.port not in (None, 443) or parts.fragment
            or (parts.query and not (redirect and parts.hostname == 'release-assets.githubusercontent.com'))):
        raise ValueError('Untrusted public source URL')


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, new_url):
        check_url(new_url, redirect=True)
        return super().redirect_request(request, fp, code, message, headers, new_url)


def fetch(job):
    url, expected, path = job
    temporary = path.with_name(path.name + '.part')
    request = urllib.request.Request(url, headers={'User-Agent': 'ale-fds-sources/1'})
    for attempt in range(8):
        digest = hashlib.sha256()
        size = 0
        try:
            with urllib.request.build_opener(SafeRedirect).open(request, timeout=180) as response, temporary.open('xb') as output:
                while chunk := response.read(1024 * 1024):
                    size += len(chunk)
                    if size > MAX_BYTES:
                        raise ValueError('Public source exceeds size limit')
                    digest.update(chunk)
                    output.write(chunk)
            if digest.hexdigest() != expected:
                raise ValueError('Public source hash mismatch: ' + path.name)
            temporary.replace(path)
            return
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.IncompleteRead) as error:
            if isinstance(error, urllib.error.HTTPError) and error.code not in (429, 500, 502, 503, 504):
                raise
            if attempt == 7:
                raise RuntimeError('Public source unavailable: ' + path.name) from error
            time.sleep(min(2 ** attempt, 30))
        finally:
            temporary.unlink(missing_ok=True)


FDS = 'https://github.com/firemodels/fds/releases/download/FDS-6.10.1/FDS-6.10.1_SMV-6.10.1_lnx.sh'
PYTHON = ('https://github.com/astral-sh/python-build-standalone/releases/download/'
          '20260325/cpython-3.14.3%2B20260325-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz')


def digest(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def tree_digest(root):
    value = hashlib.sha256()
    files = sorted(path for path in root.rglob('*') if path.is_file())
    for path in files:
        if path.is_symlink():
            raise ValueError('Unexpected distribution link')
        value.update(path.relative_to(root).as_posix().encode() + b'\0')
        value.update((b'x' if path.stat().st_mode & 0o100 else b'-') + b'\0')
        value.update(bytes.fromhex(digest(path)))
    return len(files), value.hexdigest()


def unpack(installer, destination):
    destination.mkdir()
    seen = set()
    with installer.open('rb') as stream:
        while True:
            line = stream.readline()
            if not line:
                raise ValueError('FDS installer archive marker is missing')
            if line.rstrip(b'\n') == b'__TARFILE_FOLLOWS__':
                break
        with tarfile.open(fileobj=stream, mode='r|gz') as archive:
            for item in archive:
                path = PurePosixPath(item.name)
                if not path.parts and item.isdir():
                    continue
                if (path.is_absolute() or '..' in path.parts or not path.parts
                        or (not item.isfile() and not item.isdir())):
                    raise ValueError('Unsafe FDS archive member')
                normalized = path.as_posix()
                if normalized in seen and not item.isdir():
                    raise ValueError('Duplicate FDS archive member')
                seen.add(normalized)
                archive.extract(item, path=destination)


def main():
    if len(sys.argv) != 4:
        raise ValueError('Expected asset manifest, metadata directory and output directory')
    manifest = json.loads(Path(sys.argv[1]).read_text())
    distribution = manifest['fds_distribution']
    python_assets = [x for x in manifest['assets'] if x['destination'] == 'image/assets/python314.tar.gz']
    if (manifest.get('version') != 1 or distribution['source'] != FDS
            or distribution['files'] != 1231 or len(python_assets) != 1
            or python_assets[0]['source'] != PYTHON or len(manifest['installation_metadata']) != 5):
        raise ValueError('Unexpected public distribution identity')
    for sha in (distribution['sha256'], distribution['tree_sha256'], python_assets[0]['sha256']):
        if not re.fullmatch(r'[0-9a-f]{64}', sha):
            raise ValueError('Invalid public distribution hash')
    root = Path(sys.argv[3]); root.mkdir(mode=0o755)
    installer, python_archive = root/'fds-installer.sh', root/'python314.tar.gz'
    for url in (FDS, PYTHON): check_url(url)
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(fetch, [(FDS,distribution['sha256'],installer),
                              (PYTHON,python_assets[0]['sha256'],python_archive)]))
    fds = root/'fds-smv'
    unpack(installer,fds)
    installer.unlink()
    if tree_digest(fds) != (distribution['files'], distribution['tree_sha256']):
        raise ValueError('FDS distribution tree mismatch')
    metadata = Path(sys.argv[2])
    for item in manifest['installation_metadata']:
        path = PurePosixPath(item['path'])
        if path.is_absolute() or '..' in path.parts or not path.parts:
            raise ValueError('Unsafe installation metadata path')
        source, target = metadata.joinpath(*path.parts), fds.joinpath(*path.parts)
        if source.is_symlink() or not source.is_file() or digest(source) != item['sha256'] or target.exists():
            raise ValueError('Mismatched or duplicate installation metadata')
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source,target); target.chmod(item['mode'])
    print('Verified and extracted official FDS distribution and pinned Python archive')


if __name__ == '__main__':
    main()
