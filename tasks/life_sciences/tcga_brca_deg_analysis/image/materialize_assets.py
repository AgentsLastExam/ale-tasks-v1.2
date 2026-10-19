"""Reconstruct the v1.1 TCGA-BRCA inputs and protected evaluation fixtures."""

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


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def download(source: str, destination: Path, expected: str) -> None:
    with destination.open("wb") as target:
        if source.startswith(
            "gs://ale-data-public/v1.1/life_sciences/tcga_brca_deg_analysis/base/"
        ):
            subprocess.run(
                ["gcloud", "storage", "cat", source], stdout=target, check=True
            )
        elif (
            source
            == "https://github.com/astral-sh/uv/releases/download/0.11.3/uv-x86_64-unknown-linux-gnu.tar.gz"
        ):
            with urllib.request.urlopen(source, timeout=120) as response:
                shutil.copyfileobj(response, target, length=1024 * 1024)
        else:
            raise ValueError(f"Unsupported asset source: {source}")
    if digest(destination) != expected:
        raise ValueError(f"SHA-256 mismatch for {source}")


def main() -> None:
    image = Path(__file__).resolve().parent
    task = image.parent
    roots = {task / stage / "assets" for stage in ("image", "verify", "oracle")}
    if any(root.exists() for root in roots):
        raise FileExistsError("Refusing to overwrite existing Task assets")
    password = os.environ.get("ALE_REFERENCE_ARCHIVE_PASSWORD")
    if not password:
        raise ValueError("ALE_REFERENCE_ARCHIVE_PASSWORD is required")
    manifest = json.loads((image / "asset-sources.json").read_text())
    if manifest.get("version") != 1:
        raise ValueError("Unsupported asset source manifest")

    with tempfile.TemporaryDirectory(prefix=".brca-assets-", dir=task) as directory:
        staging = Path(directory)
        sources: dict[tuple[str, str], Path] = {}
        destinations: set[Path] = set()
        members: set[tuple[str, str]] = set()
        for asset in manifest["assets"]:
            destination = Path(asset["destination"])
            if (
                destination.is_absolute()
                or ".." in destination.parts
                or len(destination.parts) < 3
                or destination.parts[0] not in {"image", "verify", "oracle"}
                or destination.parts[1] != "assets"
                or destination in destinations
            ):
                raise ValueError(
                    f"Unsafe or duplicate asset destination: {destination}"
                )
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
                member_key = (asset["source"], member.as_posix())
                if member_key not in members:
                    with py7zr.SevenZipFile(
                        source_path, mode="r", password=password
                    ) as archive:
                        if member.as_posix() not in archive.getnames():
                            raise ValueError("Missing reference archive member")
                        archive.extract(
                            path=staging / "reference", targets=[member.as_posix()]
                        )
                    members.add(member_key)
                shutil.copyfile(staging / "reference" / member, output)
            else:
                shutil.copyfile(source_path, output)
            if "output_sha256" in asset and digest(output) != asset["output_sha256"]:
                raise ValueError(f"SHA-256 mismatch for extracted member from {key[0]}")
            if asset.get("executable"):
                output.chmod(0o755)
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
