"""Restore the v1.1 metro AFC, network and runtime inputs."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

RELEASE = "gs://ale-data-public/v1.1/transport_safety/abm_hangzhou_metro/base/"


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def main() -> None:
    image = Path(__file__).resolve().parent
    task = image.parent
    root = image / "assets"
    if root.exists():
        raise FileExistsError("Refusing to overwrite existing task assets")
    manifest = json.loads((image / "asset-sources.json").read_text())
    if manifest.get("version") != 1:
        raise ValueError("Unsupported asset source manifest")
    with tempfile.TemporaryDirectory(prefix=".metro-assets-", dir=task) as directory:
        staging = Path(directory)
        destinations: set[Path] = set()
        for asset in manifest["assets"]:
            destination = Path(asset["destination"])
            if (
                destination.is_absolute()
                or ".." in destination.parts
                or len(destination.parts) < 3
                or destination.parts[:2] != ("image", "assets")
                or destination in destinations
            ):
                raise ValueError(f"Unsafe or duplicate destination: {destination}")
            destinations.add(destination)
            source = asset["source"]
            if not source.startswith(RELEASE):
                raise ValueError(f"Unexpected asset source: {source}")
            output = staging / destination
            output.parent.mkdir(parents=True, exist_ok=True)
            print(f"Downloading {destination}", flush=True)
            with output.open("wb") as stream:
                subprocess.run(
                    ["gcloud", "storage", "cat", source], stdout=stream, check=True
                )
            if digest(output) != asset["sha256"]:
                raise ValueError(f"SHA-256 mismatch for {source}")
            if asset.get("executable"):
                output.chmod(0o755)
        os.replace(staging / "image/assets", root)


if __name__ == "__main__":
    main()
