"""Fetch locked public build archives without retaining them in the image."""

import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ALLOWED_HOSTS = {'files.pythonhosted.org', 'extras.wxpython.org', 'snapshot.ubuntu.com'}
MAX_BYTES = 512 * 1024 * 1024


def check_url(url):
    parsed = urllib.parse.urlsplit(url)
    if (parsed.scheme != 'https' or parsed.hostname not in ALLOWED_HOSTS
            or parsed.username or parsed.password or parsed.port not in (None, 443)
            or parsed.query or parsed.fragment):
        raise ValueError('Untrusted runtime archive URL')


class AllowedRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, new_url):
        check_url(new_url)
        return super().redirect_request(request, fp, code, message, headers, new_url)


def fetch(item):
    filename, url, expected, directory = item
    target = directory / filename
    temporary = directory / (filename + '.part')
    request = urllib.request.Request(url, headers={'User-Agent': 'ale-runtime-fetch/1'})
    for attempt in range(8):
        digest = hashlib.sha256()
        total = 0
        try:
            with urllib.request.build_opener(AllowedRedirect).open(request, timeout=180) as response, temporary.open('xb') as output:
                while chunk := response.read(1024 * 1024):
                    total += len(chunk)
                    if total > MAX_BYTES:
                        raise ValueError('Runtime archive exceeds size limit')
                    digest.update(chunk)
                    output.write(chunk)
            if digest.hexdigest() != expected:
                raise ValueError('Runtime archive hash mismatch: ' + filename)
            temporary.replace(target)
            return
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            if (isinstance(error, urllib.error.HTTPError)
                    and error.code not in (429, 500, 502, 503, 504)):
                raise
            if attempt == 7:
                raise RuntimeError('Public runtime archive unavailable: ' + filename) from error
            time.sleep(min(2 ** attempt, 30))
        finally:
            temporary.unlink(missing_ok=True)


def main():
    lock = json.loads(Path(sys.argv[1]).read_text())
    if lock.get('version') != 1 or not isinstance(lock.get('packages'), list):
        raise ValueError('Unexpected runtime lock')
    directory = Path(sys.argv[2])
    directory.mkdir(mode=0o755)
    jobs = []
    seen = set()
    for package in lock['packages']:
        filename = package.get('file', package.get('filename'))
        expected, url = package['sha256'], package['url']
        if (not isinstance(filename, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._+~\-]*', filename)
                or filename.endswith('.part') or filename in seen
                or not isinstance(expected, str) or not re.fullmatch(r'[0-9a-f]{64}', expected)):
            raise ValueError('Invalid or duplicate runtime archive')
        check_url(url)
        seen.add(filename)
        jobs.append((filename, url, expected, directory))
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(fetch, jobs))
    if {entry.name for entry in directory.iterdir()} != seen:
        raise ValueError('Unexpected runtime download set')
    print('Downloaded and hash-checked', len(jobs), 'public runtime archives')


if __name__ == '__main__':
    main()
