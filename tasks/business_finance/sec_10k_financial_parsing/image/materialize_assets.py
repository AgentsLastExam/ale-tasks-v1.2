"""Rebuild the SEC filing corpus, verifier references and positive fixture."""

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

RELEASE = "gs://ale-data-public/v1.1/business_finance/sec_10k_financial_parsing/base/"
UV_URL = "https://github.com/astral-sh/uv/releases/download/0.11.3/uv-x86_64-unknown-linux-gnu.tar.gz"
UV_ARCHIVE_SHA256 = "c0f3236f146e55472663cfbcc9be3042a9f1092275bbe3fe2a56a6cbfd3da5ce"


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
    expected = manifest["release_files"]
    for name in expected:
        if safe_relative(name).parts[0] not in ("input", "software"):
            raise ValueError(f"Unexpected release path: {name}")

    with tempfile.TemporaryDirectory(prefix=".sec-assets-", dir=task) as directory:
        staging = Path(directory)
        image_assets = staging / "image/assets"
        verify_assets = staging / "verify/assets"
        oracle_assets = staging / "oracle/assets"
        for root in (image_assets, verify_assets, oracle_assets):
            root.mkdir(parents=True)
        for name in ("input", "software"):
            print(f"Downloading release {name} tree", flush=True)
            subprocess.run(
                [
                    "gcloud",
                    "storage",
                    "cp",
                    "--recursive",
                    RELEASE + name,
                    str(image_assets),
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=True,
            )
        actual = {
            path.relative_to(image_assets).as_posix()
            for kind in ("input", "software")
            for path in (image_assets / kind).rglob("*")
            if path.is_file()
        }
        if actual != expected.keys():
            raise ValueError("Release contains missing or unexpected files")
        for name, sha256 in expected.items():
            if digest(image_assets / name) != sha256:
                raise ValueError(f"SHA-256 mismatch for {name}")
        (image_assets / "software/python_with_task_deps.sh").chmod(0o755)

        print("Downloading uv runtime", flush=True)
        uv_archive = staging / "uv.tar.gz"
        with (
            urllib.request.urlopen(UV_URL, timeout=120) as response,
            uv_archive.open("wb") as output,
        ):
            shutil.copyfileobj(response, output, length=1024 * 1024)
        if digest(uv_archive) != UV_ARCHIVE_SHA256:
            raise ValueError("uv archive SHA-256 mismatch")
        with tarfile.open(uv_archive, "r:gz") as archive:
            member = archive.getmember("uv-x86_64-unknown-linux-gnu/uv")
            stream = archive.extractfile(member) if member.isfile() else None
            if stream is None:
                raise ValueError("Missing uv binary")
            with stream, (image_assets / "uv").open("wb") as output:
                shutil.copyfileobj(stream, output, length=1024 * 1024)
        if digest(image_assets / "uv") != manifest["uv_sha256"]:
            raise ValueError("uv binary SHA-256 mismatch")
        (image_assets / "uv").chmod(0o755)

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
        references = {
            safe_relative(name).as_posix(): sha256
            for name, sha256 in manifest["reference_files"].items()
        }
        if len(references) != 204:
            raise ValueError("Unexpected reference count")
        with py7zr.SevenZipFile(archive_path, password=password) as archive:
            files = [
                entry.filename for entry in archive.list() if not entry.is_directory
            ]
            if set(files) != references.keys() or len(files) != len(references):
                raise ValueError("Unexpected reference archive contents")
            archive.extract(path=verify_assets, targets=list(references))
        for name, sha256 in references.items():
            if digest(verify_assets / name) != sha256:
                raise ValueError(f"Reference SHA-256 mismatch: {name}")

        output = oracle_assets / "output_test_pos"
        output.mkdir()
        shutil.copytree(verify_assets / "ground_truth", output / "extractions")
        shutil.copytree(
            verify_assets / "raw_text_baselines", output / "raw_extractions"
        )
        shutil.copyfile(
            verify_assets / "qa_ground_truth.json", output / "qa_answers.json"
        )
        validation = json.loads(
            (verify_assets / "validation_manifest.json").read_text()
        )
        second = output / "run2_extractions"
        second.mkdir()
        for stem in validation["validation_filing_stems"]:
            relative = safe_relative(stem + ".json")
            if len(relative.parts) != 1:
                raise ValueError("Unsafe validation filing name")
            shutil.copyfile(
                verify_assets / "ground_truth" / relative, second / relative
            )
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
