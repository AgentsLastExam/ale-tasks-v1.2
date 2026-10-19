"""Rebuild computational materials inputs, runtime and protected references."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path

import py7zr

RELEASE = (
    "gs://ale-data-public/v1.1/physical_sciences/computational_materials_science/base/"
)
QE_URL = (
    "https://github.com/rdi-berkeley/agents-last-exam/releases/download/"
    "runtime-qe-bgw-6.7.0-4.0/qe-bgw-6.7.0-4.0-linux-x86_64.tar.zst"
)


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
    if manifest.get("version") != 1 or manifest.get("task") != task.name:
        raise ValueError("Unsupported asset manifest")

    with tempfile.TemporaryDirectory(
        prefix=".materials-assets-", dir=task
    ) as directory:
        staging = Path(directory)
        image_assets = staging / "image/assets"
        verify_assets = staging / "verify/assets"
        oracle_assets = staging / "oracle/assets"
        for root in (image_assets, verify_assets, oracle_assets):
            root.mkdir(parents=True)
        for name, expected in manifest["release_files"].items():
            relative = safe_relative(name)
            if relative.parts[0] not in ("input", "software"):
                raise ValueError(f"Unexpected release path: {name}")
            target = image_assets / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            print(f"Downloading {name}", flush=True)
            with target.open("wb") as output:
                subprocess.run(
                    ["gcloud", "storage", "cat", RELEASE + relative.as_posix()],
                    stdout=output,
                    check=True,
                )
            if digest(target) != expected:
                raise ValueError(f"SHA-256 mismatch for {name}")
        (image_assets / "software/launch_qe_bgw.sh").chmod(0o755)

        print("Downloading QE/BerkeleyGW runtime", flush=True)
        runtime = image_assets / "qe-bgw-6.7.0-4.0-linux-x86_64.tar.zst"
        with (
            urllib.request.urlopen(QE_URL, timeout=180) as response,
            runtime.open("wb") as output,
        ):
            shutil.copyfileobj(response, output, length=1024 * 1024)
        if digest(runtime) != manifest["qe_bgw_sha256"]:
            raise ValueError("QE/BerkeleyGW archive SHA-256 mismatch")

        print("Downloading protected reference", flush=True)
        reference = staging / "reference.7z"
        with reference.open("wb") as output:
            subprocess.run(
                ["gcloud", "storage", "cat", RELEASE + "reference.7z"],
                stdout=output,
                check=True,
            )
        if digest(reference) != manifest["reference_archive_sha256"]:
            raise ValueError("Reference archive SHA-256 mismatch")
        expected = {
            safe_relative(name).as_posix(): sha256
            for name, sha256 in manifest["reference_files"].items()
        }
        if len(expected) != len(manifest["reference_files"]) or any(
            Path(name).parts[0] != "silicon" for name in expected
        ):
            raise ValueError("Unexpected reference paths")
        with py7zr.SevenZipFile(reference, password=password) as archive:
            if not expected.keys() <= set(archive.getnames()):
                raise ValueError("Missing protected reference files")
            archive.extract(path=verify_assets, targets=list(expected))
        for name, sha256 in expected.items():
            if digest(verify_assets / name) != sha256:
                raise ValueError(f"Reference SHA-256 mismatch: {name}")
        shutil.copytree(verify_assets / "silicon", oracle_assets / "silicon")
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
