"""Download, hash-check and install a range of r-packages.lock.json from source, in lock order.

usage: install_r_packages.py <lock> <first> <last>

The lock lists v1.1's R package closure in dependency order (the release VM's versions, plus
mvtnorm, statmod and gridExtra, which v1.1 runs used). Each source archive is checked against
its SHA-256 before `R CMD INSTALL`; V8 links the pinned static libv8 named in the lock. Sources
are removed afterwards, so none stays in the image.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

LIBRARY = "/usr/local/lib/R/site-library"


def fetch(url: str, sha256: str, path: Path) -> None:
    if not url.startswith(("https://packagemanager.posit.co/", "https://github.com/jeroen/build-v8-static/")):
        raise ValueError(f"unexpected source {url}")
    for attempt in range(6):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "ale-task-build/1"})
            with urllib.request.urlopen(request, timeout=300) as response:
                data = response.read()
            break
        except OSError:
            if attempt == 5:
                raise
            time.sleep(2 ** attempt)
    if hashlib.sha256(data).hexdigest() != sha256:
        raise ValueError(f"SHA-256 mismatch for {url}")
    path.write_bytes(data)


def main() -> None:
    lock = json.loads(Path(sys.argv[1]).read_text())
    first, last = int(sys.argv[2]), int(sys.argv[3])
    packages = lock["packages"]
    if not 0 <= first < last <= len(packages):
        raise ValueError("invalid package range")
    with tempfile.TemporaryDirectory(prefix="r-src-") as tmp:
        root = Path(tmp)
        for item in packages[first:last]:
            name, version = item["name"], item["version"]
            if not re.fullmatch(r"[A-Za-z][A-Za-z0-9.]*", name) or not re.fullmatch(r"[0-9][A-Za-z0-9.\-]*", version):
                raise ValueError("invalid R package identity")
            archive = root / f"{name}_{version}.tar.gz"
            fetch(item["source"], item["sha256"], archive)
            env = dict(os.environ)
            if name == "V8":
                static = lock["v8_static"]
                tarball = root / "v8-static.tar.gz"
                fetch(static["source"], static["sha256"], tarball)
                subprocess.run(["tar", "-xzf", str(tarball), "-C", str(root)], check=True)
                env["V8_PKG_CFLAGS"] = f"-I{root}/v8/include"
                env["V8_PKG_LIBS"] = f"-L{root}/v8/lib -lv8_monolith"
            subprocess.run(["R", "CMD", "INSTALL", "--no-multiarch", f"--library={LIBRARY}", str(archive)],
                           check=True, env=env)


if __name__ == "__main__":
    main()
