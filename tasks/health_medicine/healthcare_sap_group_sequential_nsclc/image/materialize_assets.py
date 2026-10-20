"""Rebuild the v1.1 task inputs and isolated private scorer fixture."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import struct
import subprocess
import tempfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import py7zr


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def obtain(source: str, expected: str, output: Path) -> None:
    if not source.startswith("gs://ale-data-public/v1.1/"):
        raise ValueError(f"Unsupported asset source: {source}")
    with output.open("wb") as destination:
        subprocess.run(["gcloud", "storage", "cat", source], check=True, stdout=destination)
    if digest(output) != expected:
        raise ValueError(f"SHA-256 mismatch for {source}")


def png_fixture() -> bytes:
    # A small valid PNG for testing the scorer's file gate, not a scientific plot.
    def chunk(name: bytes, data: bytes) -> bytes:
        content = name + data
        return struct.pack(">I", len(data)) + content + struct.pack(">I", zlib.crc32(content))

    rows = b"".join(
        b"\0" + b"".join(bytes((x * 8, y * 8, (x + y) * 4)) for x in range(32))
        for y in range(32)
    )
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 32, 32, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


def make_oracle(reference_path: Path, output: Path) -> None:
    # The release has no solution bundle. This private positive scorer fixture
    # uses the hidden reference; it is neither an agent solution nor analysis.
    reference = json.loads(reference_path.read_text())
    output.mkdir(parents=True, mode=0o700)
    output.chmod(0o700)
    for filename, key in (("sample_size.json", "sample_size"), ("multiple_testing.json", "multiple_testing")):
        (output / filename).write_text(json.dumps(reference[key], indent=2) + "\n")
    boundaries = reference["boundaries"]
    with (output / "boundaries.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(boundaries[0]))
        writer.writeheader()
        writer.writerows(boundaries)
    (output / "power_curve.csv").write_text(
        "hazard_ratio,power\n0.6,0.98\n0.65,0.93\n0.7,0.85\n0.73,0.8\n0.8,0.63\n0.9,0.35\n"
    )
    for filename in ("power_curve.png", "boundary_plot.png"):
        (output / filename).write_bytes(png_fixture())
    (output / "SAP.md").write_text(
        "Private scorer fixture only; this is not a statistical analysis. "
        "The sample size, O'Brien boundary, Hochberg adjustment, futility, and overall survival "
        "terms below exercise the document gates.\n" + ("Synthetic fixture text. " * 24)
    )
    (output / "analysis.R").write_text(
        "# Private scorer fixture only; do not use as an analysis.\n"
        "# gsDesign and protocol.json are terms required by the scoring gate.\n"
        + ("# This file tests document presence and does not solve the task.\n" * 4)
    )
    for path in output.iterdir():
        path.chmod(0o600)


def main() -> None:
    image = Path(__file__).resolve().parent
    task = image.parent
    manifest = json.loads((image / "asset-sources.json").read_text())
    if manifest.get("version") != 1:
        raise ValueError("Unsupported asset source manifest")
    roots = [task / stage / "assets" for stage in ("image", "verify", "oracle")]
    if any(root.exists() or root.is_symlink() for root in roots):
        raise FileExistsError("Refusing to overwrite existing Task assets")
    password = os.environ.get("ALE_REFERENCE_ARCHIVE_PASSWORD")
    if not password:
        raise ValueError("ALE_REFERENCE_ARCHIVE_PASSWORD is required")
    with tempfile.TemporaryDirectory(prefix="ale-sap-assets-", dir=task) as directory:
        staging = Path(directory)
        inputs = staging / "image/assets/input"
        inputs.mkdir(parents=True)
        jobs = []
        with ThreadPoolExecutor(max_workers=4) as pool:
            for filename, sha256 in manifest["inputs"].items():
                if Path(filename).name != filename or filename in {".", ".."}:
                    raise ValueError("Unexpected input filename")
                jobs.append(pool.submit(obtain, f"{manifest['release_root']}/input/{filename}", sha256, inputs / filename))
            archive = staging / "reference.7z"
            jobs.append(pool.submit(obtain, f"{manifest['release_root']}/reference.7z", manifest["reference_archive_sha256"], archive))
            for job in jobs:
                job.result()
        reference = staging / "verify/assets/reference_values.json"
        reference.parent.mkdir(parents=True, mode=0o700)
        reference.parent.chmod(0o700)
        with py7zr.SevenZipFile(archive, mode="r", password=password) as archive_file:
            if archive_file.getnames().count(reference.name) != 1:
                raise ValueError("Missing or duplicate reference archive member")
            archive_file.extract(path=reference.parent, targets=[reference.name])
        if digest(reference) != manifest["reference_values_sha256"]:
            raise ValueError("SHA-256 mismatch for extracted reference")
        reference.chmod(0o600)
        make_oracle(reference, staging / "oracle/assets")
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
