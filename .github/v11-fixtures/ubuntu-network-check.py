import concurrent.futures
import urllib.error
import urllib.request

URLS = {
    'snapshot-python': 'https://snapshot.ubuntu.com/ubuntu/20260601T000000Z/pool/main/p/python3.10/python3.10-minimal_3.10.12-1~22.04.15_amd64.deb',
    'snapshot-pillow': 'https://snapshot.ubuntu.com/ubuntu/20240201T000000Z/pool/main/p/pillow/python3-pil_9.0.1-1ubuntu0.2_amd64.deb',
    'archive-python': 'https://archive.ubuntu.com/ubuntu/pool/main/p/python3.10/python3.10-minimal_3.10.12-1~22.04.15_amd64.deb',
    'security-python': 'https://security.ubuntu.com/ubuntu/pool/main/p/python3.10/python3.10-minimal_3.10.12-1~22.04.15_amd64.deb',
    'launchpad-python': 'https://launchpad.net/ubuntu/+archive/primary/+files/python3.10-minimal_3.10.12-1~22.04.15_amd64.deb',
    'snapshot-index': 'https://snapshot.ubuntu.com/ubuntu/20261009T000000Z/dists/jammy/InRelease',
    'archive-index': 'https://archive.ubuntu.com/ubuntu/dists/jammy/InRelease',
}


def check(item):
    name, url = item
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method='HEAD'), timeout=20) as response:
            return name, str(response.status)
    except urllib.error.HTTPError as error:
        return name, 'HTTP ' + str(error.code)
    except Exception as error:
        return name, type(error).__name__


with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    for name, status in pool.map(check, URLS.items()):
        print(name, status)
