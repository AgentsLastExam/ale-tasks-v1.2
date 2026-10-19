"""Reconstruct the v1.1 FF5 task's visible and protected assets."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import py7zr


def digest(path: Path) -> str:
    sha256 = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            sha256.update(block)
    return sha256.hexdigest()


def download(source: str, expected: str, output: Path) -> None:
    with output.open("wb") as destination:
        if source.startswith("gs://"):
            subprocess.run(["gcloud", "storage", "cat", source], check=True, stdout=destination)
        elif source.startswith((
            "https://github.com/astral-sh/uv/releases/download/",
            "https://mirror.cs.uchicago.edu/google-chrome/pool/main/g/google-chrome-stable/",
        )):
            with urllib.request.urlopen(source, timeout=120) as response:
                shutil.copyfileobj(response, destination)
        else:
            raise ValueError(f"Unsupported asset source: {source}")
    if digest(output) != expected:
        raise ValueError(f"SHA-256 mismatch for {source}")


def main() -> None:
    task = Path(__file__).resolve().parents[1]
    manifest = json.loads((Path(__file__).parent / "asset-sources.json").read_text())
    if manifest.get("version") != 1:
        raise ValueError("Unsupported asset source manifest")
    roots = [task / stage / "assets" for stage in ("image", "verify", "oracle")]
    if any(root.exists() for root in roots):
        raise FileExistsError("Refusing to overwrite existing Task assets")
    password = os.environ.get("ALE_REFERENCE_ARCHIVE_PASSWORD")
    if not password:
        raise ValueError("ALE_REFERENCE_ARCHIVE_PASSWORD is required")

    assets = manifest["assets"]
    sources: dict[str, str] = {}
    destinations: set[Path] = set()
    for asset in assets:
        source, sha256 = asset["source"], asset["sha256"]
        if source in sources and sources[source] != sha256:
            raise ValueError(f"Conflicting source hashes: {source}")
        sources[source] = sha256
        destination = Path(asset["destination"])
        if (
            destination.is_absolute()
            or ".." in destination.parts
            or len(destination.parts) < 3
            or destination.parts[0] not in {"image", "verify", "oracle"}
            or destination.parts[1] != "assets"
            or destination in destinations
        ):
            raise ValueError(f"Unsafe or duplicate asset destination: {destination}")
        destinations.add(destination)

    with tempfile.TemporaryDirectory(prefix="ale-ff5-assets-", dir=task) as directory:
        staging = Path(directory)
        downloads = staging / "downloads"
        downloads.mkdir()
        files = {source: downloads / str(i) for i, source in enumerate(sorted(sources))}
        with ThreadPoolExecutor(max_workers=1) as pool:
            futures = [pool.submit(download, source, expected, files[source]) for source, expected in sources.items()]
            for future in futures:
                future.result()

        reference = staging / "reference"
        for asset in assets:
            output = staging / asset["destination"]
            output.parent.mkdir(parents=True, exist_ok=True)
            source = files[asset["source"]]
            asset_format = asset.get("format")
            if asset_format == "tar.gz":
                with tarfile.open(source, mode="r:gz") as archive:
                    member = archive.getmember(asset["member"])
                    if not member.isfile() or (stream := archive.extractfile(member)) is None:
                        raise ValueError("Unexpected uv archive member")
                    with stream, output.open("wb") as target:
                        shutil.copyfileobj(stream, target)
            elif asset_format == "7z":
                member = asset["member"]
                if Path(member).name != member or member in {".", ".."}:
                    raise ValueError("Unexpected reference archive member")
                extracted = reference / member
                if not extracted.exists():
                    with py7zr.SevenZipFile(source, mode="r", password=password) as archive:
                        if archive.getnames().count(member) != 1:
                            raise ValueError("Missing or duplicate reference archive member")
                        archive.extract(path=reference, targets=[member])
                shutil.copyfile(extracted, output)
                output.chmod(0o600)
            elif asset_format == "deb-chrome":
                extracted = staging / "chrome-deb"
                subprocess.run(["dpkg-deb", "--extract", str(source), str(extracted)], check=True)
                chrome = extracted / "opt/google/chrome"
                if chrome.is_symlink() or not chrome.is_dir() or not (chrome / "chrome-sandbox").is_file():
                    raise ValueError("Unexpected Chrome package layout")
                if (chrome / "chrome-sandbox").is_symlink():
                    raise ValueError("Unexpected Chrome sandbox symlink")
                (chrome / "chrome-sandbox").chmod(0o755)
                os.replace(chrome, output)
            elif asset_format is None:
                shutil.copyfile(source, output)
                output.chmod(0o644)
            else:
                raise ValueError(f"Unsupported asset format: {asset_format}")
            if "output_sha256" in asset and digest(output) != asset["output_sha256"]:
                raise ValueError(f"SHA-256 mismatch for extracted member from {asset['source']}")
            if asset.get("executable"):
                output.chmod(0o755)
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
