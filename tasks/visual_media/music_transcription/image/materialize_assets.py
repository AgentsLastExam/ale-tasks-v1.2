"""Rebuild the prelude audio, original music scorer and scoring fixture."""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path

import py7zr

RELEASE = "gs://ale-data-public/v1.1/visual_media/music_transcription/dorico_prelude/"
MUSESCORE_URL = (
    "https://github.com/musescore/MuseScore/releases/download/v4.7.5/"
    "MuseScore-Studio-4.7.5.260831071-x86_64.AppImage"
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
    if manifest.get("version") != 1 or manifest.get("task") != task.name:
        raise ValueError("Unsupported asset manifest")

    with tempfile.TemporaryDirectory(prefix=".music-assets-", dir=task) as directory:
        staging = Path(directory)
        image_assets = staging / "image/assets"
        verify_assets = staging / "verify/assets"
        oracle_assets = staging / "oracle/assets"
        for root in (image_assets, verify_assets, oracle_assets):
            root.mkdir(parents=True)
        for name, sha256 in manifest["release_files"].items():
            relative = safe_relative(name)
            if relative.parts[0] != "input":
                raise ValueError(f"Unexpected release path: {name}")
            target = image_assets / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            print(f"Downloading {name}", flush=True)
            with target.open("wb") as output:
                subprocess.run(
                    ["gcloud", "storage", "cat", RELEASE + relative.as_posix()],
                    stdout=output,
                    check=True,
                )
            if digest(target) != sha256:
                raise ValueError(f"SHA-256 mismatch for {name}")
        shutil.copyfile(
            image_assets / "input/task_brief.json", verify_assets / "task_brief.json"
        )

        print("Downloading MuseScore verifier runtime", flush=True)
        appimage = verify_assets / "MuseScore.AppImage"
        with (
            urllib.request.urlopen(MUSESCORE_URL, timeout=180) as response,
            appimage.open("wb") as output,
        ):
            shutil.copyfileobj(response, output, length=1024 * 1024)
        if digest(appimage) != manifest["musescore_sha256"]:
            raise ValueError("MuseScore AppImage SHA-256 mismatch")

        print("Downloading protected reference", flush=True)
        archive_path = staging / "reference.7z"
        with archive_path.open("wb") as output:
            subprocess.run(
                ["gcloud", "storage", "cat", RELEASE + "reference.7z"],
                stdout=output,
                check=True,
            )
        if digest(archive_path) != manifest["reference_archive_sha256"]:
            raise ValueError("Reference archive SHA-256 mismatch")
        references = {
            safe_relative(name).as_posix(): sha256
            for name, sha256 in manifest["reference_files"].items()
        }
        if len(references) != 4 or any(
            len(Path(name).parts) != 1 for name in references
        ):
            raise ValueError("Unexpected reference paths")
        reference_dir = verify_assets / "reference"
        with py7zr.SevenZipFile(archive_path, password=password) as archive:
            files = [
                entry.filename for entry in archive.list() if not entry.is_directory
            ]
            if set(files) != references.keys() or len(files) != len(references):
                raise ValueError("Unexpected reference archive contents")
            archive.extract(path=reference_dir, targets=list(references))
        for name, sha256 in references.items():
            if digest(reference_dir / name) != sha256:
                raise ValueError(f"Reference SHA-256 mismatch: {name}")

        for name, sha256 in manifest["oracle_files"].items():
            relative = safe_relative(name)
            if len(relative.parts) != 1 or digest(task / "oracle" / relative) != sha256:
                raise ValueError(f"Oracle fixture SHA-256 mismatch: {name}")
        shutil.copyfile(
            reference_dir / "reference.mid", oracle_assets / "transcription.mid"
        )
        shutil.copyfile(
            task / "oracle/fixture.pdf", oracle_assets / "transcription.pdf"
        )
        shutil.copyfile(task / "oracle/fixture.png", oracle_assets / "overview.png")
        with (
            gzip.open(task / "oracle/fixture.musicxml.gz", "rb") as source,
            (oracle_assets / "transcription.musicxml").open("wb") as output,
        ):
            shutil.copyfileobj(source, output, length=1024 * 1024)
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
