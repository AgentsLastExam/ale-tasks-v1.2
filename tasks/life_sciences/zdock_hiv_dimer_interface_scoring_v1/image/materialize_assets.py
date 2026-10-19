"""Recreate the v1.1 inputs, uv executable, and encrypted verifier reference."""

from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import tarfile
import tempfile
import urllib.request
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

    with tempfile.TemporaryDirectory(prefix="ale-zdock-assets-", dir=task) as directory:
        staging = Path(directory)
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
            source = asset["source"]
            if source.startswith("gs://"):
                data = subprocess.run(
                    ["gcloud", "storage", "cat", source], check=True, capture_output=True
                ).stdout
            elif source.startswith("https://github.com/astral-sh/uv/releases/download/"):
                with urllib.request.urlopen(source, timeout=120) as response:
                    data = response.read()
            else:
                raise ValueError(f"Unsupported asset source: {source}")
            if hashlib.sha256(data).hexdigest() != asset["sha256"]:
                raise ValueError(f"SHA-256 mismatch for {source}")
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
                archive_path = staging / "reference.7z"
                archive_path.write_bytes(data)
                with py7zr.SevenZipFile(archive_path, mode="r", password=password) as archive:
                    if member not in archive.getnames():
                        raise ValueError("Missing reference archive member")
                    archive.extract(path=staging / "reference", targets=[member])
                data = (staging / "reference" / member).read_bytes()
            if "output_sha256" in asset and hashlib.sha256(data).hexdigest() != asset["output_sha256"]:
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
