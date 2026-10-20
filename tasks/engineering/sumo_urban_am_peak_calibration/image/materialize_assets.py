"""Reconstruct SUMO inputs, protected evaluator, and oracle generator sources."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import py7zr


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def fix_generator_paths(generator: Path, expected_sha256: str) -> None:
    script = generator.read_text()
    old = 'HERE / "evaluator_only"'
    if script.count(old) != 2:
        raise ValueError("Unexpected original gold-generator layout")
    updated = script.replace(old, 'HERE / "ground_truth"')
    if hashlib.sha256(updated.encode("utf-8")).hexdigest() != expected_sha256:
        raise ValueError("SHA-256 mismatch for transformed gold generator")
    generator.write_text(updated)


def main() -> None:
    image = Path(__file__).resolve().parent
    task = image.parent
    roots = {task / stage / "assets" for stage in ("image", "verify", "oracle")}
    if any(root.exists() for root in roots):
        raise FileExistsError("Refusing to overwrite existing Task assets")
    password = os.environ.get("ALE_REFERENCE_ARCHIVE_PASSWORD")
    if not password:
        raise ValueError("ALE_REFERENCE_ARCHIVE_PASSWORD is required")
    manifest = json.loads((image / "asset-sources.json").read_text())
    if manifest.get("version") != 1:
        raise ValueError("Unsupported asset source manifest")

    with tempfile.TemporaryDirectory(prefix=".sumo-assets-", dir=task) as directory:
        staging = Path(directory)
        sources: dict[tuple[str, str], Path] = {}
        members: set[str] = set()
        destinations: set[Path] = set()
        archive_key: tuple[str, str] | None = None
        for asset in manifest["assets"]:
            destination = Path(asset["destination"])
            source = asset["source"]
            if (
                destination.is_absolute()
                or ".." in destination.parts
                or len(destination.parts) < 3
                or destination.parts[0] not in {"image", "verify", "oracle"}
                or destination.parts[1] != "assets"
                or destination in destinations
            ):
                raise ValueError(
                    f"Unsafe or duplicate asset destination: {destination}"
                )
            if not source.startswith(
                "gs://ale-data-public/v1.1/engineering/sumo_urban_am_peak_calibration/base/"
            ):
                raise ValueError(f"Unsupported asset source: {source}")
            destinations.add(destination)
            key = (source, asset["sha256"])
            if key not in sources:
                download = staging / "downloads" / str(len(sources))
                download.parent.mkdir(parents=True, exist_ok=True)
                print(f"Downloading {destination}", flush=True)
                with download.open("wb") as output:
                    subprocess.run(
                        ["gcloud", "storage", "cat", source], stdout=output, check=True
                    )
                if digest(download) != asset["sha256"]:
                    raise ValueError(f"SHA-256 mismatch for {source}")
                sources[key] = download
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
        # The release archive contains a large runtime environment. Extract all
        # selected task files in one pass rather than unpacking that environment.
        with py7zr.SevenZipFile(
            sources[archive_key], mode="r", password=password
        ) as archive:
            if not members.issubset(set(archive.getnames())):
                raise ValueError("Missing reference archive member")
            archive.extract(path=staging / "reference", targets=sorted(members))

        for asset in manifest["assets"]:
            destination = staging / asset["destination"]
            destination.parent.mkdir(parents=True, exist_ok=True)
            if asset.get("format") == "7z":
                source = staging / "reference" / asset["member"]
            else:
                source = sources[(asset["source"], asset["sha256"])]
            shutil.copyfile(source, destination)
            if (
                "output_sha256" in asset
                and digest(destination) != asset["output_sha256"]
            ):
                raise ValueError(
                    f"SHA-256 mismatch for extracted member: {asset['member']}"
                )

        # In the release archive this generator resides in evaluator_only, but
        # its two paths still point to a nested evaluator_only directory. Fix
        # those paths for the oracle's isolated reference tree after hash check.
        generator = staging / "oracle/assets/generator/make_baselines.py"
        generator_asset = next(
            asset for asset in manifest["assets"]
            if asset["destination"] == "oracle/assets/generator/make_baselines.py"
        )
        fix_generator_paths(generator, generator_asset["transformed_sha256"])
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
