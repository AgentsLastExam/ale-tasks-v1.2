"""Rebuild the drawing task's inputs, runtime, reference and replay fixture."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

import py7zr

RELEASE = "gs://ale-data-public/v1.1/engineering/2d_drawings_to_3d_building_model/base/"
HISTORICAL = (
    "gs://ale-unified-logs-1-1/codex/gpt-6-astra_reasoning-high/"
    "engineering__2d_drawings_to_3d_building_model/v0/20261013_064128/"
    "origin_log/codex/work/build_model.py"
)
BLENDER_MIRRORS = (
    (
        "https://mirrors.ocf.berkeley.edu/blender/release/Blender4.5/"
        "blender-4.5.1-linux-x64.tar.xz"
    ),
    (
        "https://ftp.nluug.nl/pub/graphics/blender/release/Blender4.5/"
        "blender-4.5.1-linux-x64.tar.xz"
    ),
)


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def safe_relative(value: str) -> Path:
    path = Path(value)
    if path.is_absolute() or not path.parts or ".." in path.parts:
        raise ValueError(f"Unsafe asset path: {value}")
    return path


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
    if manifest.get("version") != 1:
        raise ValueError("Unsupported asset source manifest")

    with tempfile.TemporaryDirectory(prefix=".building-assets-", dir=task) as directory:
        staging = Path(directory)
        image_assets = staging / "image/assets"
        verify_assets = staging / "verify/assets"
        oracle_assets = staging / "oracle/assets"
        for root in (image_assets, verify_assets, oracle_assets):
            root.mkdir(parents=True)

        seen: set[Path] = set()
        for item in manifest["inputs"]:
            relative = safe_relative(item["path"])
            if relative in seen:
                raise ValueError(f"Duplicate input: {relative}")
            seen.add(relative)
            target = image_assets / "input" / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            print(f"Downloading input/{relative}", flush=True)
            with target.open("wb") as output:
                subprocess.run(
                    [
                        "gcloud",
                        "storage",
                        "cat",
                        RELEASE + "input/" + relative.as_posix(),
                    ],
                    stdout=output,
                    check=True,
                )
            if digest(target) != item["sha256"]:
                raise ValueError(f"SHA-256 mismatch for input/{relative}")

        blender = image_assets / "blender-4.5.1-linux-x64.tar.xz"
        for url in BLENDER_MIRRORS:
            print(f"Downloading Blender from {url}", flush=True)
            try:
                with (
                    urllib.request.urlopen(url, timeout=120) as response,
                    blender.open("wb") as output,
                ):
                    shutil.copyfileobj(response, output, length=1024 * 1024)
                if digest(blender) != manifest["blender_sha256"]:
                    raise ValueError("Blender archive SHA-256 mismatch")
                break
            except (OSError, urllib.error.URLError):
                blender.unlink(missing_ok=True)
        else:
            raise RuntimeError("Unable to download the Blender archive")
        try:
            os.link(blender, verify_assets / blender.name)
        except OSError:
            shutil.copyfile(blender, verify_assets / blender.name)

        reference = staging / "reference.7z"
        print("Downloading protected reference", flush=True)
        with reference.open("wb") as output:
            subprocess.run(
                ["gcloud", "storage", "cat", RELEASE + "reference.7z"],
                stdout=output,
                check=True,
            )
        if digest(reference) != manifest["reference_archive_sha256"]:
            raise ValueError("Reference archive SHA-256 mismatch")
        expected = {
            safe_relative(item["path"]).as_posix(): item["sha256"]
            for item in manifest["reference_files"]
        }
        if len(expected) != len(manifest["reference_files"]):
            raise ValueError("Duplicate reference path")
        with py7zr.SevenZipFile(reference, password=password) as archive:
            files = [item for item in archive.list() if not item.is_directory]
            if {item.filename for item in files} != expected.keys() or len(
                files
            ) != len(expected):
                raise ValueError("Unexpected reference archive contents")
            archive.extract(path=verify_assets / "reference", targets=list(expected))
        for relative, sha256 in expected.items():
            if digest(verify_assets / "reference" / relative) != sha256:
                raise ValueError(f"Reference file SHA-256 mismatch: {relative}")

        historical = staging / "historical.py"
        print("Downloading historical partial-credit replay", flush=True)
        with historical.open("wb") as output:
            subprocess.run(
                ["gcloud", "storage", "cat", HISTORICAL], stdout=output, check=True
            )
        if digest(historical) != manifest["historical_script_sha256"]:
            raise ValueError("Historical script SHA-256 mismatch")
        source = historical.read_text()
        original = "/media/user/data/agenthle/engineering/2d_drawings_to_3d_building_model/base"
        relocated = "/home/user/2d_drawings_to_3d_building_model/base"
        render_loop = "for key, cam in cameras.items():\n"
        if source.count(original) != 1 or source.count(render_loop) != 1:
            raise ValueError("Unexpected historical script structure")
        replay = source.replace(original, relocated).split(render_loop)[0]
        replay += 'print("HISTORICAL_MODEL_COMPLETE")\n'
        oracle = oracle_assets / "historical-build-model.py"
        oracle.write_text(replay)
        if digest(oracle) != manifest["oracle_script_sha256"]:
            raise ValueError("Partial-credit replay SHA-256 mismatch")

        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
