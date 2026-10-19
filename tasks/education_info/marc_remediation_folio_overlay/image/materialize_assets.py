"""Rebuild the MARC task's visible inputs, runtime, evaluator and oracle."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path, PurePosixPath

import py7zr

RUNTIME_REPO = "AgentsLastExam/ale-tasks-152"
RUNTIME_TAG = "v11-python312-runtime-jammy-amd64"
RUNTIME_ASSET = "python312-v1.1-jammy-amd64.tar.gz"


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


def get_runtime(staging: Path, expected: str) -> Path:
    local = os.environ.get("ALE_V11_PYTHON_RUNTIME_ARCHIVE")
    if local:
        path = Path(local).resolve(strict=True)
    else:
        subprocess.run(
            ["gh", "release", "download", RUNTIME_TAG, "--repo", RUNTIME_REPO,
             "--pattern", RUNTIME_ASSET, "--dir", str(staging)], check=True,
        )
        path = staging / RUNTIME_ASSET
    if digest(path) != expected:
        raise ValueError("Original VM Python runtime archive SHA-256 mismatch")
    return path


def unpack_runtime(path: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    seen = set()
    with tarfile.open(path, "r:gz") as archive:
        for item in archive:
            name = relative(item.name)
            if item.name in seen or not item.isfile():
                raise ValueError(f"Unexpected runtime archive entry: {item.name}")
            seen.add(item.name)
            if item.name == "COPYRIGHT":
                continue
            if item.name != "python3.12-vm" and name.parts[0] != "python3.12-stdlib":
                raise ValueError(f"Unexpected runtime archive path: {item.name}")
            source = archive.extractfile(item)
            if source is None:
                raise ValueError(f"Missing runtime data: {item.name}")
            target = destination / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with source, target.open("xb") as output:
                shutil.copyfileobj(source, output)
            target.chmod(item.mode & 0o755)
    if "python3.12-vm" not in seen or "python3.12-stdlib/os.py" not in seen:
        raise ValueError("Incomplete runtime archive")


def link_or_copy(source: str | Path, destination: str | Path) -> str | Path:
    try:
        os.link(source, destination)
        return destination
    except OSError:
        return shutil.copy2(source, destination)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source-runtime",
        action="store_true",
        help="omit the VM-derived Python archive when using Dockerfile.source",
    )
    args = parser.parse_args()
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

    with tempfile.TemporaryDirectory(prefix=".marc-assets-", dir=task) as directory:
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

        if not args.source_runtime:
            runtime = get_runtime(staging, manifest["python_runtime_sha256"])
            unpack_runtime(runtime, image_assets)
            link_or_copy(image_assets / "python3.12-vm", verify_assets / "python3.12-vm")
            shutil.copytree(
                image_assets / "python3.12-stdlib",
                verify_assets / "python3.12-stdlib",
                copy_function=link_or_copy,
            )

        reference = staging / "reference.7z"
        with reference.open("wb") as output:
            subprocess.run(
                ["gcloud", "storage", "cat", manifest["release"] + "reference.7z"],
                stdout=output, check=True,
            )
        if digest(reference) != manifest["reference_archive_sha256"]:
            raise ValueError("Reference archive SHA-256 mismatch")
        expected_files = {
            relative(name).as_posix(): sha
            for name, sha in manifest["reference_files"].items()
        }
        with py7zr.SevenZipFile(reference, password=password) as archive:
            files = [entry.filename for entry in archive.list() if not entry.is_directory]
            if set(files) != expected_files.keys() or len(files) != len(expected_files):
                raise ValueError("Unexpected reference archive contents")
            archive.extract(path=verify_assets, targets=list(expected_files))
        for name, expected in expected_files.items():
            if digest(verify_assets / name) != expected:
                raise ValueError(f"Reference SHA-256 mismatch: {name}")

        solution = task / "oracle/reference_solution.py"
        if digest(solution) != manifest["reference_solution_sha256"]:
            raise ValueError("Historical solution fixture SHA-256 mismatch")
        shutil.copytree(image_assets / "input/starter_project", oracle_assets, dirs_exist_ok=True)
        shutil.copyfile(solution, oracle_assets / "scripts/remediate_catalog.py")
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
