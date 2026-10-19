"""Rebuild the Atwood reproduction inputs and protected scoring data."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request
from pathlib import Path

import py7zr

RELEASE = "gs://ale-data-public/v1.1/social_sciences/atwood_2022_measles_vaccine_reproduction/base/"
UV_URL = "https://github.com/astral-sh/uv/releases/download/0.11.3/uv-x86_64-unknown-linux-gnu.tar.gz"
UV_ARCHIVE_SHA256 = "c0f3236f146e55472663cfbcc9be3042a9f1092275bbe3fe2a56a6cbfd3da5ce"
UV_SHA256 = "fa5fc652fa5ed5b44fa8e7dda507f27975c02f59643787fd8ab4bf36f1ba7438"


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
    if manifest.get("version") != 1:
        raise ValueError("Unsupported asset source manifest")
    for name, sha256 in manifest["oracle_files"].items():
        relative = safe_relative(name)
        if len(relative.parts) != 1 or digest(task / "oracle" / relative) != sha256:
            raise ValueError(f"Oracle script SHA-256 mismatch: {name}")

    with tempfile.TemporaryDirectory(prefix=".atwood-assets-", dir=task) as directory:
        staging = Path(directory)
        image_assets = staging / "image/assets"
        verify_assets = staging / "verify/assets"
        image_assets.mkdir(parents=True)
        verify_assets.mkdir(parents=True)
        for name, sha256 in manifest["release_files"].items():
            relative = safe_relative(name)
            if relative.parts[0] not in {"input", "software"}:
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
                raise ValueError(f"Release SHA-256 mismatch: {name}")
        for name in ("python", "unzip", "pdftotext"):
            (image_assets / "software" / name).chmod(0o755)

        print("Downloading uv", flush=True)
        uv_archive = staging / "uv.tar.gz"
        with (
            urllib.request.urlopen(UV_URL, timeout=120) as source,
            uv_archive.open("wb") as output,
        ):
            shutil.copyfileobj(source, output, length=1024 * 1024)
        if digest(uv_archive) != UV_ARCHIVE_SHA256:
            raise ValueError("uv archive SHA-256 mismatch")
        with tarfile.open(uv_archive, "r:gz") as archive:
            member = archive.getmember("uv-x86_64-unknown-linux-gnu/uv")
            stream = archive.extractfile(member) if member.isfile() else None
            if stream is None:
                raise ValueError("Missing uv binary")
            with stream, (image_assets / "uv").open("wb") as output:
                shutil.copyfileobj(stream, output, length=1024 * 1024)
        if digest(image_assets / "uv") != UV_SHA256:
            raise ValueError("uv binary SHA-256 mismatch")
        (image_assets / "uv").chmod(0o755)

        reference = staging / "reference.7z"
        print("Downloading protected reference", flush=True)
        with reference.open("wb") as output:
            subprocess.run(
                ["gcloud", "storage", "cat", RELEASE + "reference.7z"],
                stdout=output,
                check=True,
            )
        if digest(reference) != manifest["reference_archive_sha256"]:
            raise ValueError("Reference archive SHA-256 mismatch")
        expected = {
            "gold_match_vector.csv",
            "gold_paper_coefficients.json",
            "gold_verdict.json",
        }
        if set(manifest["reference_files"]) != expected:
            raise ValueError("Unexpected protected reference list")
        targets = ["hidden_gold/" + name for name in sorted(expected)]
        with py7zr.SevenZipFile(reference, password=password) as archive:
            if not set(targets).issubset(archive.getnames()):
                raise ValueError("Missing protected reference files")
            archive.extract(path=staging / "reference", targets=targets)
        for name, sha256 in manifest["reference_files"].items():
            source = staging / "reference/hidden_gold" / name
            if digest(source) != sha256:
                raise ValueError(f"Reference SHA-256 mismatch: {name}")
            shutil.copyfile(source, verify_assets / name)
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
