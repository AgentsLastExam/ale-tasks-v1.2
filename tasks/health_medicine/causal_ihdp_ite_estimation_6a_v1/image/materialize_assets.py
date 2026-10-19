"""Rebuild IHDP's visible runtime and separately protected scoring fixtures."""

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

SOURCE_PREFIX = (
    "gs://ale-data-public/v1.1/health_medicine/causal_ihdp_ite_estimation_6a_v1/base/"
)
UV_SOURCE = "https://github.com/astral-sh/uv/releases/download/0.11.3/uv-x86_64-unknown-linux-gnu.tar.gz"


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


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

    with tempfile.TemporaryDirectory(prefix=".ihdp-assets-", dir=task) as directory:
        staging = Path(directory)
        sources: dict[tuple[str, str], Path] = {}
        destinations: set[Path] = set()
        members: set[str] = set()
        archive_key: tuple[str, str] | None = None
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
                raise ValueError(f"Unsafe or duplicate destination: {destination}")
            destinations.add(destination)
            source = asset["source"]
            key = (source, asset["sha256"])
            if key not in sources:
                target = staging / "downloads" / str(len(sources))
                target.parent.mkdir(parents=True, exist_ok=True)
                print(f"Downloading {destination}", flush=True)
                with target.open("wb") as output:
                    if source.startswith(SOURCE_PREFIX):
                        subprocess.run(
                            ["gcloud", "storage", "cat", source],
                            stdout=output,
                            check=True,
                        )
                    elif source == UV_SOURCE:
                        with urllib.request.urlopen(source, timeout=120) as response:
                            shutil.copyfileobj(response, output, length=1024 * 1024)
                    else:
                        raise ValueError(f"Unsupported asset source: {source}")
                if digest(target) != asset["sha256"]:
                    raise ValueError(f"SHA-256 mismatch for {source}")
                sources[key] = target
            if asset.get("format") == "7z":
                member = Path(asset["member"])
                if member.is_absolute() or ".." in member.parts:
                    raise ValueError("Unsafe reference archive member")
                if archive_key is not None and archive_key != key:
                    raise ValueError("Unexpected second reference archive")
                archive_key = key
                members.add(member.as_posix())
            elif asset.get("format") not in (None, "tar.gz"):
                raise ValueError("Unsupported asset format")

        if archive_key is None:
            raise ValueError("Missing protected reference archive")
        with py7zr.SevenZipFile(sources[archive_key], password=password) as archive:
            if not members.issubset(set(archive.getnames())):
                raise ValueError("Missing reference archive member")
            archive.extract(path=staging / "reference", targets=sorted(members))

        for asset in manifest["assets"]:
            output = staging / asset["destination"]
            output.parent.mkdir(parents=True, exist_ok=True)
            source = sources[(asset["source"], asset["sha256"])]
            if asset.get("format") == "7z":
                shutil.copyfile(staging / "reference" / asset["member"], output)
            elif asset.get("format") == "tar.gz":
                with tarfile.open(source, mode="r:gz") as archive:
                    member = archive.getmember(asset["member"])
                    stream = archive.extractfile(member)
                    if not member.isfile() or stream is None:
                        raise ValueError("Unexpected uv archive member")
                    with output.open("wb") as target:
                        shutil.copyfileobj(stream, target)
            else:
                shutil.copyfile(source, output)
            if "output_sha256" in asset and digest(output) != asset["output_sha256"]:
                raise ValueError(f"SHA-256 mismatch for extracted asset: {output}")
            if asset.get("executable"):
                output.chmod(0o755)
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
