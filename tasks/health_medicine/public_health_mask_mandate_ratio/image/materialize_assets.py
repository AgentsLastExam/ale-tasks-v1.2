"""Rebuild the mask task inputs, isolated evaluator and oracle."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path, PurePosixPath

import py7zr


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def relative(name: str) -> Path:
    path = PurePosixPath(name)
    if path.is_absolute() or not path.parts or ".." in path.parts:
        raise ValueError(f"Unsafe asset path: {name}")
    return Path(*path.parts)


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

    with tempfile.TemporaryDirectory(prefix=".mask-assets-", dir=task) as directory:
        staging = Path(directory)
        image_assets = staging / "image/assets"
        verify_assets = staging / "verify/assets"
        oracle_assets = staging / "oracle/assets"
        for root in (image_assets, verify_assets, oracle_assets):
            root.mkdir(parents=True)
        for name, expected in manifest["release_files"].items():
            path = relative(name)
            if path.parts[0] not in ("input", "software"):
                raise ValueError(f"Unexpected release path: {name}")
            target = image_assets / path
            target.parent.mkdir(parents=True, exist_ok=True)
            print(f"Downloading {name}", flush=True)
            with target.open("wb") as output:
                subprocess.run(
                    ["gcloud", "storage", "cat", manifest["release"] + name],
                    stdout=output, check=True,
                )
            if digest(target) != expected:
                raise ValueError(f"Release SHA-256 mismatch: {name}")

        reference = staging / "reference.7z"
        with reference.open("wb") as output:
            subprocess.run(
                ["gcloud", "storage", "cat", manifest["release"] + "reference.7z"],
                stdout=output, check=True,
            )
        if digest(reference) != manifest["reference_archive_sha256"]:
            raise ValueError("Reference archive SHA-256 mismatch")
        expected_files = {relative(name).as_posix(): sha for name, sha in manifest["reference_files"].items()}
        extracted = staging / "reference"
        with py7zr.SevenZipFile(reference, password=password) as archive:
            files = [entry.filename for entry in archive.list() if not entry.is_directory]
            if set(files) != expected_files.keys() or len(files) != len(expected_files):
                raise ValueError("Unexpected reference archive contents")
            archive.extract(path=extracted, targets=list(expected_files))
        for name, expected in expected_files.items():
            if digest(extracted / name) != expected:
                raise ValueError(f"Reference SHA-256 mismatch: {name}")
        shutil.copyfile(extracted / "reference_output.json", verify_assets / "reference_output.json")
        shutil.copyfile(extracted / "reference_output.json", oracle_assets / "results.json")
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
