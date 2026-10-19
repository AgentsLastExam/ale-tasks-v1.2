"""Recreate the checked v1.1 feeder inputs and encrypted references."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

import py7zr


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
    sources: dict[tuple[str, str], bytes] = {}
    with tempfile.TemporaryDirectory(prefix="ale-feeder-assets-", dir=task) as directory:
        staging = Path(directory)
        for asset in manifest["assets"]:
            destination = Path(asset["destination"])
            if (
                destination.is_absolute()
                or ".." in destination.parts
                or len(destination.parts) < 3
                or destination.parts[0] not in {"image", "verify", "oracle"}
                or destination.parts[1] != "assets"
            ):
                raise ValueError(f"Unsafe asset destination: {destination}")
            source, expected = asset["source"], asset["sha256"]
            key = (source, expected)
            if key not in sources:
                data = subprocess.run(
                    ["gcloud", "storage", "cat", source], check=True, capture_output=True
                ).stdout
                if hashlib.sha256(data).hexdigest() != expected:
                    raise ValueError(f"SHA-256 mismatch for {source}")
                sources[key] = data
            data = sources[key]
            if "member" in asset:
                archive_path = staging / "reference.7z"
                archive_path.write_bytes(data)
                with py7zr.SevenZipFile(archive_path, mode="r", password=password) as archive:
                    member = asset["member"]
                    if member not in archive.getnames() or Path(member).name != member:
                        raise ValueError("Unexpected archive member")
                    archive.extract(path=staging / "reference", targets=[member])
                data = (staging / "reference" / member).read_bytes()
                if hashlib.sha256(data).hexdigest() != asset["output_sha256"]:
                    raise ValueError(f"SHA-256 mismatch for reference member {member}")
            output = staging / destination
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(data)
        for root in roots:
            root.parent.mkdir(parents=True, exist_ok=True)
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
