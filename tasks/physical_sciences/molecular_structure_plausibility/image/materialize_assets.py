"""Recreate the v1.1 molecular inputs and encrypted scoring fixtures."""

from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import tarfile
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import py7zr


def download(source: str, expected: str) -> bytes:
    if source.startswith("gs://"):
        data = subprocess.run(
            ["gcloud", "storage", "cat", source], check=True, capture_output=True
        ).stdout
    elif source.startswith("https://github.com/astral-sh/uv/releases/download/"):
        with urllib.request.urlopen(source, timeout=120) as response:
            data = response.read()
    else:
        raise ValueError(f"Unsupported asset source: {source}")
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"SHA-256 mismatch for {source}")
    return data


def main() -> None:
    task = Path(__file__).resolve().parents[1]
    manifest = json.loads((Path(__file__).parent / "asset-sources.json").read_text())
    if manifest.get("version") != 1:
        raise ValueError("Unsupported asset source manifest")
    roots = {task / stage / "assets" for stage in ("image", "verify", "oracle")}
    if any(root.exists() for root in roots):
        raise FileExistsError("Refusing to overwrite existing Task assets")
    password = os.environ.get("ALE_REFERENCE_ARCHIVE_PASSWORD")
    if not password:
        raise ValueError("ALE_REFERENCE_ARCHIVE_PASSWORD is required")
    assets = manifest["assets"]
    keys = sorted({(asset["source"], asset["sha256"]) for asset in assets})
    # Keep the many small release downloads from competing with other task builds.
    with ThreadPoolExecutor(max_workers=1) as pool:
        sources = dict(zip(keys, pool.map(lambda key: download(*key), keys), strict=True))

    with tempfile.TemporaryDirectory(prefix="ale-molecular-assets-", dir=task) as directory:
        staging = Path(directory)
        members: dict[tuple[str, str], bytes] = {}
        destinations: set[Path] = set()
        for asset in assets:
            destination = Path(asset["destination"])
            if (
                destination.is_absolute()
                or ".." in destination.parts
                or len(destination.parts) < 3
                or destination.parts[0] not in {"image", "verify", "oracle"}
                or destination.parts[1] != "assets"
                or destination in destinations
            ):
                raise ValueError(f"Unsafe or duplicate asset destination: {destination}")
            destinations.add(destination)
            source = asset["source"]
            data = sources[(source, asset["sha256"])]
            if asset.get("format") == "tar.gz":
                with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
                    member = archive.getmember(asset["member"])
                    if not member.isfile() or (stream := archive.extractfile(member)) is None:
                        raise ValueError("Unexpected uv archive member")
                    data = stream.read()
            elif asset.get("format") == "7z":
                member = asset["member"]
                if Path(member).name != member:
                    raise ValueError("Unexpected reference archive member")
                if (source, member) not in members:
                    archive_path = staging / "reference.7z"
                    archive_path.write_bytes(data)
                    with py7zr.SevenZipFile(archive_path, mode="r", password=password) as archive:
                        if member not in archive.getnames():
                            raise ValueError("Missing reference archive member")
                        archive.extract(path=staging / "reference", targets=[member])
                    members[(source, member)] = (staging / "reference" / member).read_bytes()
                data = members[(source, member)]
            if (
                "output_sha256" in asset
                and hashlib.sha256(data).hexdigest() != asset["output_sha256"]
            ):
                raise ValueError(f"SHA-256 mismatch for extracted member from {source}")
            output = staging / destination
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(data)
            if asset.get("executable"):
                output.chmod(0o755)
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
