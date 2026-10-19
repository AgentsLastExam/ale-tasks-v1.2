"""Rebuild the FDS release, task inputs and protected evaluation scenarios."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request
from collections import Counter
from pathlib import Path

import py7zr

RELEASE = (
    "gs://ale-data-public/v1.1/transport_safety/"
    "fds_single_compartment_detector_reconstruction/base/"
)
FDS = (
    "https://github.com/firemodels/fds/releases/download/FDS-6.10.1/"
    "FDS-6.10.1_SMV-6.10.1_lnx.sh"
)
PYTHON = (
    "https://github.com/astral-sh/python-build-standalone/releases/download/"
    "20260325/cpython-3.14.3%2B20260325-x86_64-unknown-linux-gnu-"
    "install_only_stripped.tar.gz"
)


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def tree_digest(root: Path) -> tuple[int, str]:
    result = hashlib.sha256()
    files = sorted(path for path in root.rglob("*") if path.is_file())
    for path in files:
        result.update(path.relative_to(root).as_posix().encode() + b"\0")
        result.update((b"x" if path.stat().st_mode & 0o100 else b"-") + b"\0")
        result.update(bytes.fromhex(digest(path)))
    return len(files), result.hexdigest()


def main() -> None:
    image = Path(__file__).resolve().parent
    task = image.parent
    roots = [task / stage / "assets" for stage in ("image", "verify")]
    if any(root.exists() for root in roots):
        raise FileExistsError("Refusing to overwrite existing task assets")
    password = os.environ.get("ALE_REFERENCE_ARCHIVE_PASSWORD")
    if not password:
        raise ValueError("ALE_REFERENCE_ARCHIVE_PASSWORD is required")
    manifest = json.loads((image / "asset-sources.json").read_text())
    if manifest.get("version") != 1:
        raise ValueError("Unsupported asset source manifest")
    source_uses = Counter((asset["source"], asset["sha256"]) for asset in manifest["assets"])

    with tempfile.TemporaryDirectory(prefix=".fds-assets-", dir=task) as directory:
        staging = Path(directory)
        distribution = manifest["fds_distribution"]
        if distribution["source"] != FDS:
            raise ValueError("Unexpected FDS distribution source")
        installer = staging / "fds-installer.sh"
        print("Downloading official FDS/Smokeview distribution", flush=True)
        with (
            urllib.request.urlopen(FDS, timeout=120) as response,
            installer.open("wb") as output,
        ):
            shutil.copyfileobj(response, output, length=1024 * 1024)
        if digest(installer) != distribution["sha256"]:
            raise ValueError("FDS installer SHA-256 mismatch")
        fds = staging / "image/assets/fds-smv"
        fds.mkdir(parents=True)
        with installer.open("rb") as stream:
            while True:
                line = stream.readline()
                if not line:
                    raise ValueError("FDS installer archive marker is missing")
                if line.rstrip(b"\n") == b"__TARFILE_FOLLOWS__":
                    break
            with tarfile.open(fileobj=stream, mode="r|gz") as archive:
                archive.extractall(path=fds, filter="data")
        if tree_digest(fds) != (distribution["files"], distribution["tree_sha256"]):
            raise ValueError("FDS distribution tree mismatch")
        for item in manifest["installation_metadata"]:
            relative = Path(item["path"])
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError("Unsafe installation metadata path")
            source = image / "fds-installation-metadata" / relative
            if digest(source) != item["sha256"]:
                raise ValueError(f"Installation metadata SHA-256 mismatch: {relative}")
            target = fds / relative
            if target.exists():
                raise ValueError(f"Installation metadata would overwrite {relative}")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            target.chmod(item["mode"])

        sources: dict[tuple[str, str], Path] = {}
        destinations: set[Path] = set()
        members: set[str] = set()
        archive_key: tuple[str, str] | None = None
        for asset in manifest["assets"]:
            destination = Path(asset["destination"])
            if (
                destination.is_absolute()
                or ".." in destination.parts
                or len(destination.parts) < 3
                or destination.parts[0] not in {"image", "verify"}
                or destination.parts[1] != "assets"
                or destination in destinations
            ):
                raise ValueError(f"Unsafe or duplicate destination: {destination}")
            destinations.add(destination)
            source = asset["source"]
            if not (source.startswith(RELEASE) or source == PYTHON):
                raise ValueError(f"Unsupported asset source: {source}")
            key = (source, asset["sha256"])
            if key not in sources:
                target = staging / "downloads" / str(len(sources))
                target.parent.mkdir(parents=True, exist_ok=True)
                print(f"Downloading {destination}", flush=True)
                with target.open("wb") as output:
                    if source.startswith(RELEASE):
                        subprocess.run(
                            ["gcloud", "storage", "cat", source],
                            stdout=output,
                            check=True,
                        )
                    else:
                        with urllib.request.urlopen(source, timeout=120) as response:
                            shutil.copyfileobj(response, output, length=1024 * 1024)
                if digest(target) != asset["sha256"]:
                    raise ValueError(f"SHA-256 mismatch for {source}")
                sources[key] = target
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
        with py7zr.SevenZipFile(sources[archive_key], password=password) as archive:
            if not members.issubset(set(archive.getnames())):
                raise ValueError("Missing reference archive member")
            archive.extract(path=staging / "reference", targets=sorted(members))
        for asset in manifest["assets"]:
            output = staging / asset["destination"]
            output.parent.mkdir(parents=True, exist_ok=True)
            if asset.get("format") == "7z":
                source = staging / "reference" / asset["member"]
                shutil.copyfile(source, output)
            else:
                key = (asset["source"], asset["sha256"])
                source = sources[key]
                if source_uses[key] == 1:
                    os.replace(source, output)
                else:
                    shutil.copyfile(source, output)
            if "output_sha256" in asset and digest(output) != asset["output_sha256"]:
                raise ValueError(f"SHA-256 mismatch for extracted asset: {output}")
            if asset.get("executable"):
                output.chmod(0o755)
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
