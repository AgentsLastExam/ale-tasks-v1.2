"""Rebuild the BSE task inputs, toolchain, Python runtime and reference."""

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
import zipfile
from pathlib import Path

import py7zr

QE_URL = (
    "https://github.com/rdi-berkeley/agents-last-exam/releases/download/"
    "runtime-qe-bgw-6.7.0-4.0/qe-bgw-6.7.0-4.0-linux-x86_64.tar.zst"
)
TASKS = {"mose2_bse_absorption_soc", "silicon_bse_absorption"}


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def safe_relative(value: str) -> Path:
    path = Path(value)
    if path.is_absolute() or not path.parts or ".." in path.parts:
        raise ValueError(f"Unsafe asset path: {value}")
    return path


def download(url: str, target: Path, expected: str) -> None:
    with (
        urllib.request.urlopen(url, timeout=180) as response,
        target.open("wb") as output,
    ):
        shutil.copyfileobj(response, output, length=1024 * 1024)
    if digest(target) != expected:
        raise ValueError(f"SHA-256 mismatch: {url}")


def public_cache(url: str, expected: str, cache: Path) -> Path:
    """Reuse public runtime downloads only after checking their pinned hash."""
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("Invalid SHA-256")
    final = cache / expected
    lock_path = cache / (expected + ".lock")
    if lock_path.is_symlink():
        raise ValueError("Refusing a symlink in the runtime cache")
    with lock_path.open("a+b") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        if final.is_symlink():
            raise ValueError("Refusing a symlink in the runtime cache")
        if final.exists():
            if not final.is_file() or digest(final) != expected:
                raise ValueError("Corrupt existing runtime cache entry")
            return final
        descriptor, filename = tempfile.mkstemp(prefix=".bse-download-", dir=cache)
        os.close(descriptor)
        temporary = Path(filename)
        try:
            download(url, temporary, expected)
            temporary.chmod(0o644)
            os.replace(temporary, final)
        finally:
            temporary.unlink(missing_ok=True)
        return final


def place_cached(source: Path, destination: Path, expected: str) -> None:
    """Link on one filesystem; retain a verified copy across filesystems."""
    try:
        os.link(source, destination)
    except OSError:
        shutil.copyfile(source, destination)
        if digest(destination) != expected:
            raise ValueError("Copied runtime asset SHA-256 mismatch")


def main() -> None:
    image = Path(__file__).resolve().parent
    task = image.parent
    roots = [task / stage / "assets" for stage in ("image", "verify", "oracle")]
    if any(root.exists() for root in roots):
        raise FileExistsError("Refusing to overwrite existing task assets")
    password = os.environ.get("ALE_REFERENCE_ARCHIVE_PASSWORD")
    if not password:
        raise ValueError("ALE_REFERENCE_ARCHIVE_PASSWORD is required")
    manifest = json.loads((image / "asset-sources.json").read_text())
    if manifest.get("version") != 1 or manifest.get("task") not in TASKS:
        raise ValueError("Unsupported BSE asset manifest")
    if task.name != manifest["task"]:
        raise ValueError("Task and asset manifest do not match")
    release = f"gs://ale-data-public/v1.1/physical_sciences/{task.name}/base/"
    cache_base = Path(os.environ.get("ALE_CACHE_DIR", str(Path.home() / ".cache/ale")))
    cache = Path(os.environ.get("ALE_V11_BSE_CACHE_DIR", str(cache_base / "v11-bse")))
    cache.mkdir(parents=True, exist_ok=True, mode=0o700)
    cache = cache.resolve(strict=True)

    with tempfile.TemporaryDirectory(prefix=".bse-assets-", dir=task) as directory:
        staging = Path(directory)
        image_assets = staging / "image/assets"
        verify_assets = staging / "verify/assets"
        oracle_assets = staging / "oracle/assets"
        for root in (image_assets, verify_assets, oracle_assets):
            root.mkdir(parents=True)
        for kind in ("input", "software"):
            for name, sha256 in manifest[
                kind + "s" if kind == "input" else kind
            ].items():
                relative = safe_relative(name)
                target = image_assets / kind / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                print(f"Downloading {kind}/{name}", flush=True)
                with target.open("wb") as output:
                    subprocess.run(
                        [
                            "gcloud",
                            "storage",
                            "cat",
                            release + kind + "/" + relative.as_posix(),
                        ],
                        stdout=output,
                        check=True,
                    )
                if digest(target) != sha256:
                    raise ValueError(f"SHA-256 mismatch for {kind}/{name}")
        for script in ("bootstrap_remote_software.sh", "install_software.sh"):
            (image_assets / "software" / script).chmod(0o755)
        spinor = image_assets / "software/libexec/pw2bgw-spinor.x"
        if spinor.exists():
            spinor.chmod(0o755)

        print("Preparing QE/BerkeleyGW runtime", flush=True)
        place_cached(
            public_cache(QE_URL, manifest["qe_bgw_sha256"], cache),
            image_assets / "qe-bgw-6.7.0-4.0-linux-x86_64.tar.zst",
            manifest["qe_bgw_sha256"],
        )

        python_tree = image_assets / "vm-python310"
        python_tree.mkdir()
        for item in manifest["wheels"]:
            filename = safe_relative(item["filename"])
            if len(filename.parts) != 1 or not item["url"].startswith(
                "https://files.pythonhosted.org/packages/"
            ):
                raise ValueError("Unexpected wheel source")
            print(f"Preparing {filename}", flush=True)
            archive_path = public_cache(item["url"], item["sha256"], cache)
            with zipfile.ZipFile(archive_path) as archive:
                for member in archive.infolist():
                    relative = safe_relative(member.filename.rstrip("/"))
                    if member.is_dir() or ".data" in relative.parts[0]:
                        continue
                    target = python_tree / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(member) as source, target.open("wb") as output:
                        shutil.copyfileobj(source, output, length=1024 * 1024)

        deb_root = staging / "debs"
        deb_root.mkdir()
        for item in manifest["debs"]:
            filename = safe_relative(item["filename"])
            if len(filename.parts) != 1 or item["url"] != (
                "https://launchpad.net/ubuntu/+archive/primary/+files/" + filename.name
            ):
                raise ValueError("Unexpected Debian package source")
            print(f"Preparing {filename}", flush=True)
            package = public_cache(item["url"], item["sha256"], cache)
            subprocess.run(
                ["dpkg-deb", "--extract", str(package), str(deb_root / "unpacked")],
                check=True,
            )
        distribution = deb_root / "unpacked/usr/lib/python3/dist-packages"
        shutil.copytree(distribution, python_tree, dirs_exist_ok=True)
        for name, sha256 in manifest["python_files"].items():
            relative = safe_relative(name)
            target = python_tree / relative
            if not target.is_file() or digest(target) != sha256:
                raise ValueError(f"Historical Python file mismatch: {name}")

        reference = staging / "reference.7z"
        print("Downloading protected reference", flush=True)
        with reference.open("wb") as output:
            subprocess.run(
                ["gcloud", "storage", "cat", release + "reference.7z"],
                stdout=output,
                check=True,
            )
        if digest(reference) != manifest["reference_archive_sha256"]:
            raise ValueError("Reference archive SHA-256 mismatch")
        expected = {
            safe_relative(name).as_posix(): sha
            for name, sha in manifest["reference_files"].items()
        }
        if len(expected) != len(manifest["reference_files"]):
            raise ValueError("Duplicate reference path")
        reference_dir = verify_assets / "reference"
        with py7zr.SevenZipFile(reference, password=password) as archive:
            files = [entry for entry in archive.list() if not entry.is_directory]
            if {entry.filename for entry in files} != expected.keys() or len(
                files
            ) != len(expected):
                raise ValueError("Unexpected reference archive contents")
            archive.extract(path=reference_dir, targets=list(expected))
        for name, sha256 in expected.items():
            if digest(reference_dir / name) != sha256:
                raise ValueError(f"Reference SHA-256 mismatch: {name}")
        shutil.copytree(reference_dir, oracle_assets / "output")
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
