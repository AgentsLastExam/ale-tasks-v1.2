"""Fetch and check public R build sources without adding them to the solver image."""
import hashlib
import http.client
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

INITIAL_HOSTS = {'packagemanager.posit.co', 'github.com'}
REDIRECT_HOSTS = INITIAL_HOSTS | {'release-assets.githubusercontent.com', 'rspm-sync.rstudio.com'}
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
    request = urllib.request.Request(url, headers={'User-Agent': 'ale-sap-sources/1'})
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


def main():
    root = Path(sys.argv[3])
    root.mkdir(mode=0o755)
    r_src, v8 = root / 'r-src', root / 'v8'
    r_src.mkdir()
    v8.mkdir()
    lock = json.loads(Path(sys.argv[1]).read_text())
    packages = lock['packages']
    if not isinstance(packages, list) or len(packages) != 72:
        raise ValueError('Unexpected R package lock')
    names = set()
    jobs = []
    for item in packages:
        name, version, url, sha = item['name'], item['version'], item['source'], item['sha256']
        if (not re.fullmatch(r'[A-Za-z][A-Za-z0-9.]*', name)
                or not re.fullmatch(r'[0-9][A-Za-z0-9.\-]*', version)
                or name in names or not re.fullmatch(r'[0-9a-f]{64}', sha)):
            raise ValueError('Invalid R package identity')
        check_url(url)
        if urllib.parse.urlsplit(url).hostname != 'packagemanager.posit.co':
            raise ValueError('Unexpected R source host')
        names.add(name)
        jobs.append((url, sha, r_src / (name + '_' + version + '.tar.gz')))
    static = json.loads(Path(sys.argv[2]).read_text())['v8_static']
    if (static['filename'] != 'v8-rocky-8-amd64.tar.gz'
            or not re.fullmatch(r'[0-9a-f]{64}', static['sha256'])
            or static['source'] != 'https://github.com/jeroen/build-v8-static/releases/download/12.4.254.21/v8-rocky-8-amd64.tar.gz'):
        raise ValueError('Unexpected V8 source identity')
    check_url(static['source'])
    jobs.append((static['source'], static['sha256'], v8 / static['filename']))
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(fetch, jobs))
    if len(list(r_src.iterdir())) != 72 or len(list(v8.iterdir())) != 1:
        raise ValueError('Unexpected public source set')
    print('Downloaded and hash-checked 72 R sources and one V8 archive')


if __name__ == '__main__':
    main()
