"""Reconstruct the release VM's Python 3.10 site packages from pinned sources."""

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def safe_relative(value: str) -> Path:
    path = Path(value)
    if path.is_absolute() or not path.parts or ".." in path.parts:
        raise ValueError(f"Unsafe runtime path: {value}")
    return path


def download(item: dict, cache: Path, kind: str) -> Path:
    filename = safe_relative(item["filename"])
    if len(filename.parts) != 1:
        raise ValueError("Unexpected runtime filename")
    if kind == "wheel":
        valid = item["url"].startswith("https://files.pythonhosted.org/packages/")
    else:
        valid = item["url"] == (
            "https://launchpad.net/ubuntu/+archive/primary/+files/" + filename.name
        )
    if not valid:
        raise ValueError("Unexpected runtime source")
    target = cache / filename
    print(f"Downloading {filename}", flush=True)
    for attempt in range(5):
        try:
            with (
                urllib.request.urlopen(item["url"], timeout=180) as response,
                target.open("wb") as output,
            ):
                shutil.copyfileobj(response, output, length=1024 * 1024)
            break
        except (urllib.error.URLError, TimeoutError):
            target.unlink(missing_ok=True)
            if attempt == 4:
                raise
            time.sleep(2**attempt)
    if digest(target) != item["sha256"]:
        raise ValueError(f"SHA-256 mismatch: {filename}")
    return target


def install(manifest: Path, destination: Path) -> None:
    sources = json.loads(manifest.read_text())
    if sources.get("version") != 1 or destination.exists():
        raise ValueError("Unsupported manifest or existing runtime destination")
    with tempfile.TemporaryDirectory(prefix="bse-python310-") as directory:
        root = Path(directory)
        destination.mkdir(parents=True)
        for item in sources["wheels"]:
            wheel = download(item, root, "wheel")
            with zipfile.ZipFile(wheel) as archive:
                for member in archive.infolist():
                    relative = safe_relative(member.filename.rstrip("/"))
                    if member.is_dir() or ".data" in relative.parts[0]:
                        continue
                    target = destination / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(member) as source, target.open("wb") as output:
                        shutil.copyfileobj(source, output, length=1024 * 1024)
        unpacked = root / "debs"
        for item in sources["debs"]:
            package = download(item, root, "deb")
            subprocess.run(["dpkg-deb", "--extract", str(package), str(unpacked)], check=True)
        distribution = unpacked / "usr/lib/python3/dist-packages"
        shutil.copytree(distribution, destination, dirs_exist_ok=True)
        for name, expected in sources["python_files"].items():
            target = destination / safe_relative(name)
            if not target.is_file() or digest(target) != expected:
                raise ValueError(f"Historical Python file mismatch: {name}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: install-vm-python310.py MANIFEST DESTINATION")
    install(Path(sys.argv[1]), Path(sys.argv[2]))
