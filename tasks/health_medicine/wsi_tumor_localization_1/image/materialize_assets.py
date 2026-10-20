"""Rebuild the center-point slide, protected annotation and historical fixture."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

import py7zr

RELEASE = (
    "gs://ale-data-public/v1.1/health_medicine/wsi_tumor_localization_1/center_point/"
)
TRAJECTORY = (
    "gs://ale-unified-logs-1-1/codex/gpt-6-astra_reasoning-high/"
    "health_medicine__wsi_tumor_localization_1/v0/20261011_045250/trajectory.json"
)


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def stage_local_input(source_root: Path, relative: str, target: Path, *, link: bool) -> None:
    """Reuse a local release input; hard links are an explicit space-saving opt-in."""
    source = source_root / relative
    for path in (source, *source.relative_to(source_root).parents):
        candidate = path if path.is_absolute() else source_root / path
        if candidate.is_symlink():
            raise ValueError(f"Unexpected symlink in local input: {relative}")
    if not source.is_file():
        raise ValueError(f"Missing or non-regular local input: {relative}")
    if link:
        # The cache and the staged input now share an inode. Neither may be
        # modified until the image is built; do not chmod or rewrite it here.
        os.link(source, target, follow_symlinks=False)
    else:
        subprocess.run(["cp", "--reflink=auto", "--", str(source), str(target)], check=True)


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
    expected_inputs = {
        "runtime_env/pyproject.toml",
        "tumor_001.tif",
        "wsi_tools.py",
    }
    if set(manifest["inputs"]) != expected_inputs:
        raise ValueError("Unexpected input list")
    local_input = os.environ.get("ALE_V11_WSI_INPUT_DIR")
    link_setting = os.environ.get("ALE_V11_WSI_LINK_INPUTS", "0")
    if link_setting not in {"0", "1"} or (link_setting == "1" and not local_input):
        raise ValueError("ALE_V11_WSI_LINK_INPUTS=1 requires ALE_V11_WSI_INPUT_DIR")
    input_root = Path(local_input).resolve(strict=True) if local_input else None
    if input_root is not None and not input_root.is_dir():
        raise ValueError("ALE_V11_WSI_INPUT_DIR must be a directory")

    with tempfile.TemporaryDirectory(prefix=".wsi-assets-", dir=task) as directory:
        staging = Path(directory)
        image_assets = staging / "image/assets"
        verify_assets = staging / "verify/assets"
        oracle_assets = staging / "oracle/assets"
        for root in (image_assets, verify_assets, oracle_assets):
            root.mkdir(parents=True)
        for relative, expected in manifest["inputs"].items():
            target = image_assets / "input" / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if input_root is not None:
                print(f"Staging local input/{relative}", flush=True)
                stage_local_input(input_root, relative, target, link=link_setting == "1")
            else:
                print(f"Downloading input/{relative}", flush=True)
                with target.open("wb") as output:
                    subprocess.run(
                        ["gcloud", "storage", "cat", RELEASE + "input/" + relative],
                        stdout=output,
                        check=True,
                    )
            if digest(target) != expected:
                raise ValueError(f"SHA-256 mismatch for input/{relative}")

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
        expected_reference = {"ground_truth.json", "tumor_001.xml"}
        if set(manifest["reference_files"]) != expected_reference:
            raise ValueError("Unexpected reference list")
        with py7zr.SevenZipFile(reference, password=password) as archive:
            names = archive.getnames()
            if not expected_reference.issubset(names):
                raise ValueError("Missing protected reference files")
            archive.extract(path=verify_assets, targets=list(expected_reference))
        for relative, expected in manifest["reference_files"].items():
            if digest(verify_assets / relative) != expected:
                raise ValueError(f"SHA-256 mismatch for reference/{relative}")

        trajectory = staging / "trajectory.json"
        print("Downloading historical trajectory", flush=True)
        with trajectory.open("wb") as output:
            subprocess.run(
                ["gcloud", "storage", "cat", TRAJECTORY], stdout=output, check=True
            )
        if digest(trajectory) != manifest["trajectory_sha256"]:
            raise ValueError("Historical trajectory SHA-256 mismatch")
        steps = json.loads(trajectory.read_text())["steps"]
        candidates = [
            step["message"]
            for step in steps
            if step.get("source") == "agent"
            and isinstance(step.get("message"), str)
            and step["message"].lstrip().startswith('{"x":')
        ]
        if len(candidates) != 1:
            raise ValueError("Unexpected historical prediction")
        prediction = json.loads(candidates[0])
        if set(prediction) != {"x", "y"}:
            raise ValueError("Unexpected historical prediction fields")
        oracle = oracle_assets / "prediction.json"
        oracle.write_text(json.dumps(prediction) + "\n")
        if digest(oracle) != manifest["oracle_sha256"]:
            raise ValueError("Historical prediction SHA-256 mismatch")
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
