"""Reconstruct v1.1 Kubernetes incident evidence and the protected oracle."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

import py7zr

SOURCE_PREFIX = (
    "gs://ale-data-public/v1.1/computing_math/k8s_payment_api_root_cause_analysis/base/"
)


def main() -> None:
    image = Path(__file__).resolve().parent
    task = image.parent
    roots = (task / "image/assets", task / "oracle/assets")
    if any(root.exists() for root in roots):
        raise FileExistsError("Refusing to overwrite existing task assets")
    password = os.environ.get("ALE_REFERENCE_ARCHIVE_PASSWORD")
    if not password:
        raise ValueError("ALE_REFERENCE_ARCHIVE_PASSWORD is required")
    manifest = json.loads((image / "asset-sources.json").read_text())
    if manifest.get("version") != 1:
        raise ValueError("Unsupported asset source manifest")

    with tempfile.TemporaryDirectory(prefix=".k8s-assets-", dir=task) as directory:
        staging = Path(directory)
        destinations: set[Path] = set()
        for asset in manifest["assets"]:
            destination = Path(asset["destination"])
            if (
                destination.is_absolute()
                or ".." in destination.parts
                or len(destination.parts) < 3
                or destination.parts[:2]
                not in (("image", "assets"), ("oracle", "assets"))
                or destination in destinations
            ):
                raise ValueError(f"Unsafe or duplicate destination: {destination}")
            destinations.add(destination)
            source = asset["source"]
            if not source.startswith(SOURCE_PREFIX):
                raise ValueError(f"Unsupported asset source: {source}")
            print(f"Downloading {destination}", flush=True)
            data = subprocess.run(
                ["gcloud", "storage", "cat", source], check=True, capture_output=True
            ).stdout
            if hashlib.sha256(data).hexdigest() != asset["sha256"]:
                raise ValueError(f"SHA-256 mismatch for {source}")
            if asset.get("format") == "7z":
                member = asset["member"]
                if Path(member).name != member:
                    raise ValueError("Unsafe reference archive member")
                archive_path = staging / "reference.7z"
                archive_path.write_bytes(data)
                with py7zr.SevenZipFile(archive_path, password=password) as archive:
                    if member not in archive.getnames():
                        raise ValueError("Missing reference archive member")
                    archive.extract(path=staging / "reference", targets=[member])
                data = (staging / "reference" / member).read_bytes()
                if hashlib.sha256(data).hexdigest() != asset["output_sha256"]:
                    raise ValueError(f"SHA-256 mismatch for archive member {member}")
            elif asset.get("format") is not None:
                raise ValueError("Unsupported asset format")
            output = staging / destination
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(data)
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
