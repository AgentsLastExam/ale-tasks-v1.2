"""Rebuild low-thrust task inputs and protected numerical references."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

import py7zr

RELEASE = "gs://ale-data-public/v1.1/engineering/aerospace_low_thrust_trajectory/base/"


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def asset_key(asset: dict) -> tuple[str, str, str | None]:
    member = asset.get("member") if asset.get("format") == "7z" else None
    return asset["source"], asset["sha256"], member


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
    with tempfile.TemporaryDirectory(
        prefix=".aerospace-assets-", dir=task
    ) as directory:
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
            if not source.startswith(RELEASE):
                raise ValueError(f"Unsupported asset source: {source}")
            key = (source, asset["sha256"])
            if key not in sources:
                target = staging / "downloads" / str(len(sources))
                target.parent.mkdir(parents=True, exist_ok=True)
                print(f"Downloading {destination}", flush=True)
                with target.open("wb") as output:
                    subprocess.run(
                        ["gcloud", "storage", "cat", source], stdout=output, check=True
                    )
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
            elif asset.get("format") is not None:
                raise ValueError("Unsupported asset format")
        if archive_key is None:
            raise ValueError("Missing protected reference archive")
        with py7zr.SevenZipFile(sources[archive_key], password=password) as archive:
            if not members.issubset(set(archive.getnames())):
                raise ValueError("Missing reference archive member")
            archive.extract(path=staging / "reference", targets=sorted(members))
        remaining = Counter(asset_key(asset) for asset in manifest["assets"])
        for asset in manifest["assets"]:
            output = staging / asset["destination"]
            output.parent.mkdir(parents=True, exist_ok=True)
            if asset.get("format") == "7z":
                source = staging / "reference" / asset["member"]
            else:
                source = sources[(asset["source"], asset["sha256"])]
            if not source.is_file() or source.is_symlink():
                raise ValueError(f"Expected a regular staged asset: {source}")
            key = asset_key(asset)
            remaining[key] -= 1
            if remaining[key]:
                shutil.copyfile(source, output)
            else:
                os.replace(source, output)
            if "output_sha256" in asset and digest(output) != asset["output_sha256"]:
                raise ValueError(f"SHA-256 mismatch for extracted asset: {output}")
            if asset.get("executable"):
                output.chmod(0o755)
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
