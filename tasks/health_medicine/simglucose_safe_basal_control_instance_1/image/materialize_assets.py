"""Recreate the v1.1 task inputs and encrypted verifier references."""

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
    roots = {task / stage / "assets" for stage in ("image", "verify")}
    if any(root.exists() for root in roots):
        raise FileExistsError("Refusing to overwrite existing Task assets")
    password = os.environ.get("ALE_REFERENCE_ARCHIVE_PASSWORD")
    if not password:
        raise ValueError("ALE_REFERENCE_ARCHIVE_PASSWORD is required")

    with tempfile.TemporaryDirectory(prefix="ale-simglucose-assets-", dir=task) as directory:
        staging = Path(directory)
        sources: dict[tuple[str, str], bytes] = {}
        members: dict[str, bytes] = {}
        for asset in manifest["assets"]:
            destination = Path(asset["destination"])
            if (
                destination.is_absolute()
                or ".." in destination.parts
                or len(destination.parts) < 3
                or destination.parts[0] not in {"image", "verify"}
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
                member = asset["member"]
                member_path = Path(member)
                if member_path.is_absolute() or ".." in member_path.parts:
                    raise ValueError(f"Unsafe archive member: {member}")
                if member not in members:
                    archive_path = staging / "reference.7z"
                    archive_path.write_bytes(data)
                    with py7zr.SevenZipFile(archive_path, mode="r", password=password) as archive:
                        if member not in archive.getnames():
                            raise ValueError(f"Missing archive member: {member}")
                        archive.extract(path=staging / "reference", targets=[member])
                    members[member] = (staging / "reference" / member_path).read_bytes()
                data = members[member]
                if hashlib.sha256(data).hexdigest() != asset["output_sha256"]:
                    raise ValueError(f"SHA-256 mismatch for reference member {member}")
            output = staging / destination
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(data)
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
