"""Rebuild the MPC container inputs from the pinned v1.1 and upstream sources."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def download(source: str, destination: Path) -> None:
    with destination.open("wb") as target:
        if source.startswith(
            "gs://ale-data-public/v1.1/engineering/mpc_control_building_v1/base/"
        ):
            subprocess.run(
                ["gcloud", "storage", "cat", source], stdout=target, check=True
            )
        elif source.startswith(
            "https://github.com/NatLabRockies/EnergyPlus/releases/download/v22.1.0/"
        ):
            with urllib.request.urlopen(source, timeout=120) as response:
                shutil.copyfileobj(response, target, length=1024 * 1024)
        else:
            raise ValueError(f"Unsupported asset source: {source}")


def main() -> None:
    image = Path(__file__).resolve().parent
    task = image.parent
    root = image / "assets"
    if root.exists():
        raise FileExistsError(f"Refusing to overwrite existing task assets: {root}")
    manifest = json.loads((image / "asset-sources.json").read_text())
    if manifest.get("version") != 1:
        raise ValueError("Unsupported asset source manifest")

    # Use a temporary sibling so that neither interrupted downloads nor failed
    # checksums leave a partial image context that appears ready to build.
    with tempfile.TemporaryDirectory(prefix=".mpc-assets-", dir=image) as directory:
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
                raise ValueError(
                    f"Unsafe or duplicate asset destination: {destination}"
                )
            destinations.add(destination)
            output = staging / destination
            output.parent.mkdir(parents=True, exist_ok=True)
            print(f"Downloading {destination}", flush=True)
            download(asset["source"], output)
            if digest(output) != asset["sha256"]:
                raise ValueError(f"SHA-256 mismatch for {asset['source']}")
        os.replace(staging / "image/assets", task / "image/assets")


if __name__ == "__main__":
    main()
