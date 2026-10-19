"""Rebuild the MERFISH runtime, inputs and isolated scorer probe from v1.1."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from collections import Counter
from pathlib import Path

import py7zr

RELEASE = "gs://ale-data-public/v1.1/life_sciences/merfish_image_decoding_segmentation_1/base/"
UV = "https://github.com/astral-sh/uv/releases/download/0.11.3/uv-x86_64-unknown-linux-gnu.tar.gz"
PYTHON = "https://github.com/astral-sh/python-build-standalone/releases/download/20260325/cpython-3.11.15%2B20260325-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz"


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def download(source: str, output: Path, expected: str) -> None:
    with output.open("wb") as target:
        if source.startswith(RELEASE):
            subprocess.run(
                ["gcloud", "storage", "cat", source], stdout=target, check=True
            )
        elif source in {UV, PYTHON}:
            with urllib.request.urlopen(source, timeout=120) as response:
                shutil.copyfileobj(response, target, length=1024 * 1024)
        else:
            raise ValueError(f"Unsupported asset source: {source}")
    if digest(output) != expected:
        raise ValueError(f"SHA-256 mismatch for {source}")


def main() -> None:
    image = Path(__file__).resolve().parent
    task = image.parent
    roots = {task / stage / "assets" for stage in ("image", "verify", "oracle")}
    if any(root.exists() for root in roots):
        raise FileExistsError("Refusing to overwrite existing task assets")
    password = os.environ.get("ALE_REFERENCE_ARCHIVE_PASSWORD")
    if not password:
        raise ValueError("ALE_REFERENCE_ARCHIVE_PASSWORD is required")
    manifest = json.loads((image / "asset-sources.json").read_text())
    if manifest.get("version") != 1:
        raise ValueError("Unsupported asset source manifest")
    source_uses = Counter((asset["source"], asset["sha256"]) for asset in manifest["assets"])

    with tempfile.TemporaryDirectory(prefix=".merfish-assets-", dir=task) as directory:
        staging = Path(directory)
        sources: dict[tuple[str, str], Path] = {}
        destinations: set[Path] = set()
        for asset in manifest["assets"]:
            destination = Path(asset["destination"])
            if (
                destination.is_absolute()
                or ".." in destination.parts
                or len(destination.parts) < 3
                or destination.parts[0] not in {"image", "verify"}
                or destination.parts[1] != "assets"
                or destination in destinations
            ):
                raise ValueError(f"Unsafe or duplicate destination: {destination}")
            destinations.add(destination)
            key = (asset["source"], asset["sha256"])
            if key not in sources:
                source_path = staging / "downloads" / str(len(sources))
                source_path.parent.mkdir(parents=True, exist_ok=True)
                print(f"Downloading {destination}", flush=True)
                download(key[0], source_path, key[1])
                sources[key] = source_path
            source_path = sources[key]
            output = staging / destination
            output.parent.mkdir(parents=True, exist_ok=True)
            if asset.get("format") == "tar.gz":
                with tarfile.open(source_path, mode="r:gz") as archive:
                    member = archive.getmember(asset["member"])
                    stream = archive.extractfile(member)
                    if not member.isfile() or stream is None:
                        raise ValueError("Unexpected uv archive member")
                    with output.open("wb") as target:
                        shutil.copyfileobj(stream, target)
            elif asset.get("format") == "7z":
                member = Path(asset["member"])
                if member.is_absolute() or ".." in member.parts:
                    raise ValueError("Unsafe reference archive member")
                with py7zr.SevenZipFile(
                    source_path, mode="r", password=password
                ) as archive:
                    if member.as_posix() not in archive.getnames():
                        raise ValueError("Missing protected reference member")
                    archive.extract(
                        path=staging / "reference", targets=[member.as_posix()]
                    )
                shutil.copyfile(staging / "reference" / member, output)
            elif asset.get("format") is None:
                if source_uses[key] == 1:
                    os.replace(source_path, output)
                else:
                    shutil.copyfile(source_path, output)
            else:
                raise ValueError("Unsupported asset format")
            if "output_sha256" in asset and digest(output) != asset["output_sha256"]:
                raise ValueError(f"SHA-256 mismatch for extracted asset: {destination}")
            if asset.get("executable"):
                output.chmod(0o755)
        subprocess.run(
            [
                sys.executable,
                str(task / "oracle" / "generate_probe.py"),
                str(staging / "verify/assets/reference/benchmark_results.csv"),
                str(staging / "image/assets/input/codebook.json"),
                str(staging / "oracle/assets"),
            ],
            check=True,
        )
        probe = manifest["oracle_probe"]
        if set(probe) != {
            "decoded_transcripts.csv",
            "segmentation.tiff",
            "cell_by_gene.csv",
            "quality_metrics.json",
        }:
            raise ValueError("Unexpected oracle probe manifest")
        for name, expected in probe.items():
            if digest(staging / "oracle/assets" / name) != expected:
                raise ValueError(f"SHA-256 mismatch for oracle probe: {name}")
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
