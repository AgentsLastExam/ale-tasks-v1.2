"""Reconstruct the selected v1.1 TP53 browser task and its score fixture."""

from __future__ import annotations

import hashlib
import html
import json
import math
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


def make_oracle(reference_path: Path, output: Path) -> None:
    # The release does not ship a solution SVG. Build a private positive score
    # fixture from the release's hidden, experimentally derived signal profile.
    # This verifies the scorer and is not intended as an agent-visible solver.
    reference = json.loads(reference_path.read_text())
    signal = [float(value) for value in reference["signal_profile"]]
    if len(signal) < 12 or not all(map(math.isfinite, signal)):
        raise ValueError("Unexpected reference signal profile")
    low, high = min(signal), max(signal)
    if low == high:
        raise ValueError("Reference signal has no variation")
    points = " ".join(
        f"{100 + 800 * i / (len(signal) - 1):.6f},"
        f"{180 - 100 * (value - low) / (high - low):.6f}"
        for i, value in enumerate(signal)
    )
    start, end = int(reference["start"]), int(reference["end"])
    labels = [
        f"UCSC Genome Browser {reference['assembly']}",
        f"{reference['gene']} locus {reference['chrom']}",
        *(str(start + (end - start) * i // 4) for i in range(5)),
        "ENCFF960SSF VCF structural variant track",
        "K562 H3K27ac ChIP-seq signal BigWig wgEncodeBroadHistoneK562H3k27acStdSig",
    ]
    text = "".join(
        f'<text x="20" y="{20 + i * 18}">{html.escape(label)}</text>'
        for i, label in enumerate(labels)
    )
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 250">'
        f'{text}<polyline points="{points}" fill="none" stroke="blue" '
        'stroke-width="2"/></svg>'
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(svg, encoding="utf-8")
    output.chmod(0o600)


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

    with tempfile.TemporaryDirectory(prefix="ale-tp53-assets-", dir=task) as directory:
        staging = Path(directory)
        downloads = staging / "downloads"
        downloads.mkdir()
        files = {source: downloads / str(i) for i, source in enumerate(sorted(sources))}
        with ThreadPoolExecutor(max_workers=4) as pool:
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
                # Both paths are in the same staging filesystem. Linking the
                # verified download avoids another full copy of the BigWig.
                os.link(source, output)
                output.chmod(0o644)
            else:
                raise ValueError(f"Unsupported asset format: {asset_format}")
            if "output_sha256" in asset and digest(output) != asset["output_sha256"]:
                raise ValueError(f"SHA-256 mismatch for extracted member from {asset['source']}")
            if asset.get("executable"):
                output.chmod(0o755)
        make_oracle(
            staging / "verify/assets/expected_view.json",
            staging / "oracle/assets/output_test_pos/output.svg",
        )
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
