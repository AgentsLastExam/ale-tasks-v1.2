"""Download the locked Blender archive from the release mirrors."""
from __future__ import annotations
import hashlib
import http.client
import os
import urllib.error
import urllib.request
from pathlib import Path

SHA256 = '085a7ed4ed80c3cb66783bad76f236f39897de5d33884abd133e0c6db94c0f14'
URLS = (
    'https://mirrors.ocf.berkeley.edu/blender/release/Blender4.5/blender-4.5.1-linux-x64.tar.xz',
    'https://ftp.nluug.nl/pub/graphics/blender/release/Blender4.5/blender-4.5.1-linux-x64.tar.xz',
)


def download(destination: Path) -> None:
    if destination.exists() or destination.is_symlink():
        raise FileExistsError('Refusing to overwrite archive')
    temporary = destination.with_name(destination.name + '.part')
    if temporary.exists() or temporary.is_symlink():
        raise FileExistsError('Refusing to overwrite temporary archive')
    for url in URLS:
        value = hashlib.sha256()
        try:
            with urllib.request.urlopen(url, timeout=120) as response, temporary.open('xb') as output:
                while block := response.read(1024 * 1024):
                    value.update(block)
                    output.write(block)
            if value.hexdigest() != SHA256:
                raise ValueError('Blender archive checksum mismatch')
            os.replace(temporary, destination)
            return
        except (OSError, ValueError, http.client.HTTPException) as error:
            temporary.unlink(missing_ok=True)
            print('Blender mirror failed:', type(error).__name__, flush=True)
    raise RuntimeError('Unable to retrieve the pinned Blender archive')


if __name__ == '__main__':
    download(Path('/tmp/blender.tar.xz'))
