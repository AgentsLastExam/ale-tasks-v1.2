"""Rebuild humanoid policy inputs and protected verdicts from v1.1."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

import py7zr

RELEASE = "gs://ale-data-public/v1.1/engineering/humanoid_wbc_policy_evaluation/base/"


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
    roots = [task / stage / "assets" for stage in ("image", "verify")]
    if any(root.exists() for root in roots):
        raise FileExistsError("Refusing to overwrite existing task assets")
    password = os.environ.get("ALE_REFERENCE_ARCHIVE_PASSWORD")
    if not password:
        raise ValueError("ALE_REFERENCE_ARCHIVE_PASSWORD is required")
    manifest = json.loads((image / "asset-sources.json").read_text())
    if manifest.get("version") != 1 or manifest.get("task") != task.name:
        raise ValueError("Unsupported asset manifest")

    with tempfile.TemporaryDirectory(prefix=".humanoid-assets-", dir=task) as directory:
        staging = Path(directory)
        image_assets = staging / "image/assets"
        verify_assets = staging / "verify/assets"
        for root in (image_assets, verify_assets):
            root.mkdir(parents=True)
        for name, sha256 in manifest["release_files"].items():
            relative = safe_relative(name)
            if relative.parts[0] != "input":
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
            if digest(target) != sha256:
                raise ValueError(f"SHA-256 mismatch for {name}")

        print("Downloading protected reference", flush=True)
        archive_path = staging / "reference.7z"
        with archive_path.open("wb") as output:
            subprocess.run(
                ["gcloud", "storage", "cat", RELEASE + "reference.7z"],
                stdout=output,
                check=True,
            )
        if digest(archive_path) != manifest["reference_archive_sha256"]:
            raise ValueError("Reference archive SHA-256 mismatch")
        references = manifest["reference_files"]
        if set(references) != {"expected_verdicts.json"}:
            raise ValueError("Unexpected reference paths")
        with py7zr.SevenZipFile(archive_path, password=password) as archive:
            files = [
                entry.filename for entry in archive.list() if not entry.is_directory
            ]
            if files != ["expected_verdicts.json"]:
                raise ValueError("Unexpected reference archive contents")
            archive.extract(path=verify_assets, targets=files)
        if (
            digest(verify_assets / "expected_verdicts.json")
            != references["expected_verdicts.json"]
        ):
            raise ValueError("Protected verdict SHA-256 mismatch")
        for root in roots:
            os.replace(staging / root.relative_to(task), root)
        print("Full eight-video oracle remains unavailable.", flush=True)


if __name__ == "__main__":
    main()
