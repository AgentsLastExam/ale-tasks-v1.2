"""Rebuild the marrow annotation inputs, runtime and protected reference."""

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

RELEASE = "gs://ale-data-public/v1.1/life_sciences/tms_marrow_cell_type_annotation_instance_1/base/"
UV = "https://github.com/astral-sh/uv/releases/download/0.11.3/uv-x86_64-unknown-linux-gnu.tar.gz"


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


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

    with tempfile.TemporaryDirectory(prefix=".tms-assets-", dir=task) as directory:
        staging = Path(directory)
        destinations: set[Path] = set()
        for asset in manifest["assets"]:
            dest = Path(asset["destination"])
            if (
                dest.is_absolute()
                or ".." in dest.parts
                or len(dest.parts) < 3
                or dest.parts[0] not in {"image", "verify"}
                or dest.parts[1] != "assets"
                or dest in destinations
            ):
                raise ValueError(f"Unsafe or duplicate asset destination: {dest}")
            destinations.add(dest)
            source = asset["source"]
            if not (source.startswith(RELEASE) or source == UV):
                raise ValueError(f"Unsupported asset source: {source}")
            print(f"Downloading {dest}", flush=True)
            download = staging / "download"
            with download.open("wb") as output:
                if source.startswith(RELEASE):
                    subprocess.run(
                        ["gcloud", "storage", "cat", source], stdout=output, check=True
                    )
                else:
                    with urllib.request.urlopen(source, timeout=120) as response:
                        shutil.copyfileobj(response, output, length=1024 * 1024)
            if digest(download) != asset["sha256"]:
                raise ValueError(f"SHA-256 mismatch for {source}")
            target = staging / dest
            target.parent.mkdir(parents=True, exist_ok=True)
            if asset.get("format") == "tar.gz":
                if (
                    source != UV
                    or asset.get("member") != "uv-x86_64-unknown-linux-gnu/uv"
                ):
                    raise ValueError("Unexpected uv archive member")
                with tarfile.open(download, "r:gz") as archive:
                    member = archive.getmember(asset["member"])
                    stream = archive.extractfile(member) if member.isfile() else None
                    if stream is None:
                        raise ValueError("Missing uv binary")
                    with stream, target.open("wb") as output:
                        shutil.copyfileobj(stream, output, length=1024 * 1024)
            elif asset.get("format") == "7z":
                if (
                    source != RELEASE + "reference.7z"
                    or asset.get("member") != "ground_truth.csv"
                ):
                    raise ValueError("Unexpected reference archive member")
                with py7zr.SevenZipFile(download, password=password) as archive:
                    if "ground_truth.csv" not in archive.getnames():
                        raise ValueError("Missing ground truth")
                    archive.extract(
                        path=staging / "reference", targets=["ground_truth.csv"]
                    )
                shutil.copyfile(staging / "reference/ground_truth.csv", target)
            elif asset.get("format") is None:
                os.replace(download, target)
            else:
                raise ValueError("Unsupported asset format")
            if "output_sha256" in asset and digest(target) != asset["output_sha256"]:
                raise ValueError(f"SHA-256 mismatch for extracted asset: {dest}")
            if asset.get("executable"):
                target.chmod(0o755)
        reference = (staging / "verify/assets/ground_truth.csv").read_bytes()
        header = b"cell_id,cell_type\n"
        if not reference.startswith(header):
            raise ValueError("Unexpected ground-truth header")
        predictions = b"cell_id,predicted_cell_type\n" + reference[len(header) :]
        if (
            hashlib.sha256(predictions).hexdigest()
            != manifest["oracle_predictions_sha256"]
        ):
            raise ValueError("Unexpected reference-derived oracle")
        output = staging / "oracle/assets/predictions.csv"
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(predictions)
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
