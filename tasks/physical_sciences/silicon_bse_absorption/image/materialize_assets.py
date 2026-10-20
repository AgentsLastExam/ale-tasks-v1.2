"""Rebuild the BSE task inputs, toolchain, Python runtime and reference."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import py7zr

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
