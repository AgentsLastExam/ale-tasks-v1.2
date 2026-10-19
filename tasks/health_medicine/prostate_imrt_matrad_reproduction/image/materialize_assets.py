"""Rebuild prostate inputs and separate, protected v1.1 reference assets."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path

import py7zr

RELEASE = (
    "gs://ale-data-public/v1.1/health_medicine/prostate_imrt_matrad_reproduction/base/"
)
MICROMAMBA = (
    "https://github.com/mamba-org/micromamba-releases/releases/download/"
    "2.5.0-2/micromamba-linux-64"
)


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def relative(value: str) -> Path:
    path = Path(value)
    if path.is_absolute() or not path.parts or ".." in path.parts:
        raise ValueError(f"Unsafe asset path: {value}")
    return path


def cloud_download(source: str, output: Path, expected: str) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("wb") as stream:
        subprocess.run(["gcloud", "storage", "cat", source], stdout=stream, check=True)
    if digest(output) != expected:
        raise ValueError(f"SHA-256 mismatch for {source}")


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
    if (
        manifest.get("version") != 1
        or manifest.get("release") != RELEASE
        or manifest.get("micromamba_url") != MICROMAMBA
    ):
        raise ValueError("Unsupported asset source manifest")

    with tempfile.TemporaryDirectory(prefix=".prostate-assets-", dir=task) as directory:
        staging = Path(directory)
        input_root = staging / "image/assets/input"
        print("Downloading v1.1 input manifest", flush=True)
        cloud_download(
            RELEASE + "input/manifest.json",
            input_root / "manifest.json",
            manifest["input_manifest_sha256"],
        )
        inputs = json.loads((input_root / "manifest.json").read_text())
        if not isinstance(inputs, dict) or len(inputs) != 105:
            raise ValueError("Unexpected input manifest")
        for name, expected in sorted(inputs.items()):
            path = relative(name)
            print(f"Downloading input/{path}", flush=True)
            cloud_download(
                RELEASE + "input/" + path.as_posix(), input_root / path, expected
            )

        software = staging / "image/assets/software/run_matrad.sh"
        cloud_download(
            RELEASE + "software/run_matrad.sh", software, manifest["software_sha256"]
        )
        software.chmod(0o755)

        binary = staging / "micromamba"
        print("Downloading pinned micromamba", flush=True)
        with (
            urllib.request.urlopen(MICROMAMBA, timeout=120) as response,
            binary.open("wb") as output,
        ):
            shutil.copyfileobj(response, output, length=1024 * 1024)
        if digest(binary) != manifest["micromamba_sha256"]:
            raise ValueError("SHA-256 mismatch for micromamba")
        for stage in ("image", "verify"):
            target = staging / stage / "assets/micromamba"
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(binary, target)
            target.chmod(0o755)
        for name in ("rtplan-linux-64.lock", "python-requirements.txt"):
            shutil.copyfile(image / name, staging / "verify/assets" / name)

        mappings = manifest["reference_members"]
        members: set[str] = set()
        destinations: set[Path] = set()
        for item in mappings:
            member = relative(item["member"])
            destination = relative(item["destination"])
            if (
                len(destination.parts) < 3
                or destination.parts[0] not in {"verify", "oracle"}
                or destination.parts[1] != "assets"
                or destination in destinations
            ):
                raise ValueError(
                    f"Unsafe or duplicate reference destination: {destination}"
                )
            destinations.add(destination)
            members.add(member.as_posix())
        archive_path = staging / "reference.7z"
        print("Downloading protected reference archive", flush=True)
        cloud_download(
            RELEASE + "reference.7z", archive_path, manifest["reference_archive_sha256"]
        )
        with py7zr.SevenZipFile(archive_path, password=password) as archive:
            if not members.issubset(set(archive.getnames())):
                raise ValueError("Missing reference archive member")
            archive.extract(path=staging / "reference", targets=sorted(members))
        for item in mappings:
            source = staging / "reference" / relative(item["member"])
            if digest(source) != item["sha256"]:
                raise ValueError(f"SHA-256 mismatch for {item['member']}")
            target = staging / relative(item["destination"])
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
        shutil.copyfile(
            input_root / "dicom/RTSTRUCT.dcm",
            staging / "oracle/assets/gold/RTSTRUCT_corrupted.dcm",
        )
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
