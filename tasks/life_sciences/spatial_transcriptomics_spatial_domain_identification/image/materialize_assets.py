"""Rebuild the Visium inputs, protected annotations and scorer fixture."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

RELEASE = (
    "gs://ale-data-public/v1.1/life_sciences/"
    "spatial_transcriptomics_spatial_domain_identification/base/"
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


def reuse_assets(source: Path, destination: Path, expected: dict[str, str]) -> None:
    """Verify and hard-link an existing immutable asset tree on the same filesystem."""
    source = source.resolve(strict=True)
    expected_paths = {safe_relative(name).as_posix() for name in expected}
    actual_paths = set()
    for path in source.rglob("*"):
        if path.is_symlink():
            raise ValueError(f"Source asset tree contains a symlink: {path}")
        if path.is_file():
            actual_paths.add(path.relative_to(source).as_posix())
        elif not path.is_dir():
            raise ValueError(f"Source asset tree contains a special file: {path}")
    if actual_paths != expected_paths:
        raise ValueError("Existing asset tree contains missing or unexpected files")
    for name, sha256 in expected.items():
        path = source / safe_relative(name)
        if digest(path) != sha256:
            raise ValueError(f"SHA-256 mismatch for {name}")
        target = destination / safe_relative(name)
        target.parent.mkdir(parents=True, exist_ok=True)
        # Hard links avoid a second large copy. They also mean that both trees
        # must remain immutable after verification.
        os.link(path, target, follow_symlinks=False)


def make_oracle(task: Path, image: Path, reference: Path, oracle: Path) -> None:
    with (image / "input/data/slice_config.csv").open(newline="") as stream:
        slices = list(csv.DictReader(stream))
    if len(slices) != 12 or len({row["slice_id"] for row in slices}) != 12:
        raise ValueError("Unexpected slice configuration")
    per_slice = oracle / "per_slice"
    per_slice.mkdir()
    with (oracle / "summary.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("slice_id", "n_clusters_pred"))
        for row in slices:
            slice_id = row["slice_id"]
            if not slice_id.isdigit():
                raise ValueError("Invalid slice identifier")
            writer.writerow((slice_id, row["n_clusters"]))
            source = reference / f"manual_annotations/{slice_id}_manual_annotations.tsv"
            with source.open(newline="") as annotations:
                records = list(csv.DictReader(annotations, delimiter="\t"))
            fill = "L3" if row["n_clusters"] == "5" else "L1"
            target = per_slice / f"{slice_id}_labels.csv"
            with target.open("w", newline="") as labels:
                label_writer = csv.writer(labels)
                label_writer.writerow(("barcode", "predicted_label"))
                label_writer.writerows(
                    (
                        record["barcode"],
                        record["layer"] if record["layer"] != "NA" else fill,
                    )
                    for record in records
                )
    (oracle / "manifest.json").write_text(
        json.dumps(
            {
                "has_graph": True,
                "has_embedding": True,
                "has_clustering": True,
                "seed": 19,
                "method": "Reference fixture for scorer validation",
            }
        )
        + "\n"
    )
    for name, target in (
        ("fixture-umap.csv", per_slice / "151673_umap.csv"),
        ("fixture-overlay.png", oracle / "umap_overlay_151673.png"),
    ):
        shutil.copyfile(task / "oracle" / name, target)


def main() -> None:
    image = Path(__file__).resolve().parent
    task = image.parent
    roots = [task / stage / "assets" for stage in ("image", "verify", "oracle")]
    if any(root.exists() for root in roots):
        raise FileExistsError("Refusing to overwrite existing task assets")
    local_source = os.environ.get("ALE_V11_SPATIAL_ASSET_SOURCE")
    password = os.environ.get("ALE_REFERENCE_ARCHIVE_PASSWORD")
    if not local_source and not password:
        raise ValueError("ALE_REFERENCE_ARCHIVE_PASSWORD is required")
    manifest = json.loads((image / "asset-sources.json").read_text())
    if manifest.get("version") != 1 or manifest.get("task") != task.name:
        raise ValueError("Unsupported asset manifest")
    expected = manifest["release_files"]
    for name in expected:
        if safe_relative(name).parts[0] not in ("input", "software"):
            raise ValueError(f"Unexpected release path: {name}")

    with tempfile.TemporaryDirectory(prefix=".spatial-assets-", dir=task) as directory:
        staging = Path(directory)
        image_assets = staging / "image/assets"
        verify_assets = staging / "verify/assets"
        oracle_assets = staging / "oracle/assets"
        for root in (image_assets, verify_assets, oracle_assets):
            root.mkdir(parents=True)
        if local_source:
            source_task = Path(local_source).resolve(strict=True)
            if os.stat(source_task).st_dev != os.stat(staging).st_dev:
                raise ValueError("Local source and staging must be on the same filesystem for hard links")
            references = {
                safe_relative(name).as_posix(): sha256
                for name, sha256 in manifest["reference_files"].items()
            }
            if len(references) != 12 or any(
                Path(name).parts[0] != "manual_annotations" for name in references
            ):
                raise ValueError("Unexpected reference paths")
            reuse_assets(source_task / "image/assets", image_assets, expected)
            reuse_assets(source_task / "verify/assets", verify_assets, references)
            for name in ("uv", "python3.12"):
                if (image_assets / "software" / name).stat().st_mode & 0o777 != 0o755:
                    raise ValueError(f"Source software wrapper does not have mode 755: {name}")
            make_oracle(task, image_assets, verify_assets, oracle_assets)
            for root in roots:
                os.replace(staging / root.relative_to(task), root)
            return
        for name in ("input", "software"):
            print(f"Downloading release {name} tree", flush=True)
            subprocess.run(
                [
                    "gcloud",
                    "storage",
                    "cp",
                    "--recursive",
                    RELEASE + name,
                    str(image_assets),
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=True,
            )
        actual = {
            path.relative_to(image_assets).as_posix()
            for kind in ("input", "software")
            for path in (image_assets / kind).rglob("*")
            if path.is_file()
        }
        if actual != expected.keys():
            raise ValueError("Release contains missing or unexpected files")
        for name, sha256 in expected.items():
            if digest(image_assets / name) != sha256:
                raise ValueError(f"SHA-256 mismatch for {name}")
        for name in ("uv", "python3.12"):
            (image_assets / "software" / name).chmod(0o755)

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
        if len(references) != 12 or any(
            Path(name).parts[0] != "manual_annotations" for name in references
        ):
            raise ValueError("Unexpected reference paths")
        import py7zr

        with py7zr.SevenZipFile(archive_path, password=password) as archive:
            files = [
                entry.filename for entry in archive.list() if not entry.is_directory
            ]
            if set(files) != references.keys() or len(files) != len(references):
                raise ValueError("Unexpected reference archive contents")
            archive.extract(path=verify_assets, targets=list(references))
        for name, sha256 in references.items():
            if digest(verify_assets / name) != sha256:
                raise ValueError(f"Reference SHA-256 mismatch: {name}")
        make_oracle(task, image_assets, verify_assets, oracle_assets)
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
