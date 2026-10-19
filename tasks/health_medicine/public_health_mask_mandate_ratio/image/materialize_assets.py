"""Rebuild the mask task's inputs, R runtime, evaluator and oracle."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath

import py7zr

RUNTIME_REPO = "AgentsLastExam/ale-tasks-152"
RUNTIME_TAG = "v11-r453-mask-runtime-jammy-amd64"
RUNTIME_ASSET = "r453-mask-v1.1-jammy-amd64.tar.gz"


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
    local = os.environ.get("ALE_V11_R453_MASK_RUNTIME_ARCHIVE")
    if local:
        path = Path(local).resolve(strict=True)
    else:
        subprocess.run(
            ["gh", "release", "download", RUNTIME_TAG, "--repo", RUNTIME_REPO,
             "--pattern", RUNTIME_ASSET, "--dir", str(staging)], check=True,
        )
        path = staging / RUNTIME_ASSET
    if digest(path) != expected:
        raise ValueError("Original VM R runtime archive SHA-256 mismatch")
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
            if name.parts[0] == "runtime-licenses":
                continue
            if name.parts[0] not in ("etc", "usr"):
                raise ValueError(f"Unexpected runtime archive path: {item.name}")
            source = archive.extractfile(item)
            if source is None:
                raise ValueError(f"Missing runtime data: {item.name}")
            target = destination / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with source, target.open("xb") as output:
                shutil.copyfileobj(source, output)
            target.chmod(item.mode & 0o755)
    required = {"usr/bin/R", "usr/bin/Rscript", "usr/lib/R/lib/libR.so",
                "usr/local/lib/R/site-library/dplyr/DESCRIPTION"}
    if not required <= seen:
        raise ValueError("Incomplete R runtime archive")


def stage_source_packages(lock_path: Path, destination: Path) -> None:
    """Stage pinned sources; reuse a partial, hash-checked package cache."""
    lock = json.loads(lock_path.read_text())
    packages = lock.get("packages", [])
    if lock.get("version") != 1 or lock.get("r_base_core_version") != "4.5.3-1.2204.0" or len(packages) != 31:
        raise ValueError("Unexpected R package lock")
    cache_value = os.environ.get("ALE_V11_MASK_PACKAGE_DIR")
    cache = Path(cache_value).resolve() if cache_value else None
    destination.mkdir(parents=True)
    names = set()
    jobs = []
    for item in packages:
        name, version, source, expected = (item[k] for k in ("name", "version", "source", "sha256"))
        if (not re.fullmatch(r"[A-Za-z][A-Za-z0-9.]*", name)
                or not re.fullmatch(r"[0-9][A-Za-z0-9.\-]*", version)
                or not re.fullmatch(r"[0-9a-f]{64}", expected)
                or not source.startswith("https://packagemanager.posit.co/cran/")
                or item.get("library") not in {"site", "recommended"}
                or name in names):
            raise ValueError("Invalid or duplicate R package source")
        names.add(name)
        filename = f"{name}_{version}.tar.gz"
        jobs.append((source, expected, destination / filename, cache / filename if cache else None))

    def obtain(job):
        source, expected, target, cached = job
        if cached is not None and cached.is_file():
            if digest(cached) != expected:
                raise ValueError(f"Cached package SHA-256 mismatch: {cached.name}")
            try:
                os.link(cached, target)
            except OSError:
                shutil.copyfile(cached, target)
        else:
            with urllib.request.urlopen(source, timeout=120) as response, target.open("xb") as output:
                shutil.copyfileobj(response, output)
        if digest(target) != expected:
            raise ValueError(f"R package SHA-256 mismatch: {target.name}")

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(obtain, jobs))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-runtime", action="store_true", help="stage R package sources for Dockerfile.source")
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

        if args.source_runtime:
            stage_source_packages(image / "source-r-packages.lock.json", image_assets / "r-src")
        else:
            runtime = get_runtime(staging, manifest["r_runtime_sha256"])
            unpack_runtime(runtime, image_assets / "r")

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
