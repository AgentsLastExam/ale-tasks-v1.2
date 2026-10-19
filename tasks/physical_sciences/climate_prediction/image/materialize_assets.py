"""Restore the masked climate data and isolated scoring fixtures."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import py7zr

RELEASE = "gs://ale-data-public/v1.1/physical_sciences/climate_prediction/base/"
ORIGINAL = "gs://agenthle/physical_sciences/climate_prediction/base/"


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def tree_digest(root: Path) -> tuple[int, str]:
    paths = sorted(
        (path for path in root.rglob("*") if path.is_file()),
        key=lambda path: path.relative_to(root).as_posix(),
    )
    value = hashlib.sha256()
    for path in paths:
        value.update(path.relative_to(root).as_posix().encode())
        value.update(b"\0")
        value.update(bytes.fromhex(digest(path)))
    return len(paths), value.hexdigest()


def main() -> None:
    image = Path(__file__).resolve().parent
    task = image.parent
    roots = [task / stage / "assets" for stage in ("image", "verify", "oracle")]
    if any(root.exists() for root in roots):
        raise FileExistsError("Refusing to overwrite existing task assets")
    password = os.environ.get("ALE_REFERENCE_ARCHIVE_PASSWORD")
    if not password:
        raise ValueError("ALE_REFERENCE_ARCHIVE_PASSWORD is required")
    manifest = json.loads((image / "asset-sources.json").read_text())
    if (
        manifest.get("version") != 1
        or manifest["zarr"]["source"] != RELEASE + "input/data.zarr"
    ):
        raise ValueError("Unexpected asset source manifest")

    with tempfile.TemporaryDirectory(prefix=".climate-assets-", dir=task) as directory:
        staging = Path(directory)
        inputs = staging / "image/assets/input"
        inputs.mkdir(parents=True)
        print("Downloading masked climate Zarr store", flush=True)
        subprocess.run(
            [
                "gcloud",
                "storage",
                "cp",
                "-r",
                manifest["zarr"]["source"],
                str(inputs),
                "--quiet",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
        )
        count, actual = tree_digest(inputs / "data.zarr")
        if (
            count != manifest["zarr"]["file_count"]
            or actual != manifest["zarr"]["tree_sha256"]
        ):
            raise ValueError("Masked climate Zarr tree hash mismatch")

        sources: dict[tuple[str, str], Path] = {}
        destinations: set[Path] = set()
        members: set[str] = set()
        reference_key: tuple[str, str] | None = None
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
            if not (source.startswith(ORIGINAL) or source == RELEASE + "reference.7z"):
                raise ValueError(f"Unexpected asset source: {source}")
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
                if reference_key is not None and reference_key != key:
                    raise ValueError("Unexpected second reference archive")
                reference_key = key
                members.add(member.as_posix())
            elif asset.get("format") is not None:
                raise ValueError("Unexpected asset format")
        if reference_key is None:
            raise ValueError("Missing protected reference archive")
        with py7zr.SevenZipFile(sources[reference_key], password=password) as archive:
            if not members.issubset(set(archive.getnames())):
                raise ValueError("Missing reference archive member")
            archive.extract(path=staging / "reference", targets=sorted(members))
        for asset in manifest["assets"]:
            output = staging / asset["destination"]
            output.parent.mkdir(parents=True, exist_ok=True)
            source = (
                staging / "reference" / asset["member"]
                if asset.get("format") == "7z"
                else sources[(asset["source"], asset["sha256"])]
            )
            shutil.copyfile(source, output)
            if "output_sha256" in asset and digest(output) != asset["output_sha256"]:
                raise ValueError(f"SHA-256 mismatch for {asset['destination']}")
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
