"""Recreate the selected v1.1 radiomics inputs and protected score fixtures."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path, PurePosixPath

import py7zr


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def relative(value: str) -> Path:
    path = PurePosixPath(value)
    if path.is_absolute() or not path.parts or ".." in path.parts:
        raise ValueError(f"Unsafe input path: {value}")
    return Path(*path.parts)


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
    expected = {
        relative(name).as_posix(): sha for name, sha in manifest["input_files"].items()
    }
    if len(expected) != len(manifest["input_files"]) or len(expected) != 847:
        raise ValueError("Unexpected input file manifest")

    with tempfile.TemporaryDirectory(prefix=".nsclc-assets-", dir=task) as temporary:
        staging = Path(temporary)
        image_assets = staging / "image/assets"
        verify_assets = staging / "verify/assets"
        oracle_assets = staging / "oracle/assets"
        for root in (image_assets, verify_assets, oracle_assets):
            root.mkdir(parents=True)
        for root in (verify_assets, oracle_assets):
            root.chmod(0o700)

        # Offline replay accepts a completed local copy, but never trusts it
        # without checking every name and content digest against the release.
        local = os.environ.get("ALE_V11_NSCLC_INPUT_DIR")
        if local:
            source = Path(local).resolve(strict=True)
            # A local source is useful for offline reconstruction.  Use a
            # reflink when the backing filesystem supports cloning this data;
            # GNU cp safely falls back to an ordinary copy otherwise.
            subprocess.run(
                [
                    "cp",
                    "--archive",
                    "--reflink=auto",
                    "--",
                    str(source),
                    str(image_assets / "input"),
                ],
                check=True,
            )
        else:
            subprocess.run(
                [
                    "gcloud",
                    "storage",
                    "cp",
                    "--recursive",
                    manifest["release"] + "input",
                    str(image_assets),
                ],
                check=True,
            )
        input_root = image_assets / "input"
        entries = list(input_root.rglob("*"))
        if any(
            path.is_symlink() or not (path.is_file() or path.is_dir())
            for path in entries
        ):
            raise ValueError("Unexpected link or special file in input tree")
        actual = {
            path.relative_to(input_root).as_posix()
            for path in entries
            if path.is_file()
        }
        if actual != expected.keys():
            raise ValueError("Release input files differ from the pinned manifest")
        for name, sha in expected.items():
            if digest(input_root / name) != sha:
                raise ValueError(f"Input SHA-256 mismatch: {name}")

        archive = staging / "reference.7z"
        local_reference = os.environ.get("ALE_V11_NSCLC_REFERENCE_ARCHIVE")
        if local_reference:
            shutil.copyfile(Path(local_reference).resolve(strict=True), archive)
        else:
            with archive.open("wb") as output:
                subprocess.run(
                    ["gcloud", "storage", "cat", manifest["release"] + "reference.7z"],
                    stdout=output,
                    check=True,
                )
        if digest(archive) != manifest["reference_archive_sha256"]:
            raise ValueError("Reference archive SHA-256 mismatch")
        with py7zr.SevenZipFile(archive, password=password) as package:
            if (
                sum(
                    item.filename == "ground_truth.csv" and not item.is_directory
                    for item in package.list()
                )
                != 1
            ):
                raise ValueError("Expected one ground truth file")
            package.extract(
                path=verify_assets / "reference", targets=["ground_truth.csv"]
            )
        ground_truth = verify_assets / "reference/ground_truth.csv"
        if digest(ground_truth) != manifest["ground_truth_sha256"]:
            raise ValueError("Ground truth SHA-256 mismatch")
        ground_truth.chmod(0o600)

        # This is a verifier fixture derived from hidden labels, not a solver.
        # It reproduces the pre-existing oracle byte-for-byte.
        with (
            ground_truth.open(newline="") as source,
            (oracle_assets / "risk_scores.csv").open("w", newline="") as output,
        ):
            reader, writer = csv.DictReader(source), csv.writer(output)
            writer.writerow(("PatientID", "risk_score"))
            for row in reader:
                writer.writerow((row["PatientID"], -float(row["survival_time_days"])))
        if digest(oracle_assets / "risk_scores.csv") != manifest["oracle_sha256"]:
            raise ValueError("Oracle fixture SHA-256 mismatch")
        (oracle_assets / "risk_scores.csv").chmod(0o600)
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
