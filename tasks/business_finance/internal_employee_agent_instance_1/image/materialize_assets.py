"""Recreate the release assets for this Task from immutable, checked content."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path


def main() -> None:
    task = Path(__file__).resolve().parents[1]
    manifest = json.loads((Path(__file__).parent / "asset-sources.json").read_text())
    if manifest.get("version") != 1:
        raise ValueError("Unsupported asset source manifest")
    assets = manifest["assets"]
    roots = {task / stage / "assets" for stage in ("image", "verify", "oracle")}
    if any(root.exists() for root in roots):
        raise FileExistsError("Refusing to overwrite existing Task assets")
    sources: dict[tuple[str, str], bytes] = {}
    with tempfile.TemporaryDirectory(prefix="ale-task-assets-", dir=task) as directory:
        staging = Path(directory)
        for asset in assets:
            destination = Path(asset["destination"])
            if destination.is_absolute() or ".." in destination.parts or len(destination.parts) < 3:
                raise ValueError(f"Unsafe asset destination: {destination}")
            if (
                destination.parts[0] not in {"image", "verify", "oracle"}
                or destination.parts[1] != "assets"
            ):
                raise ValueError(f"Asset is outside a permitted root: {destination}")
            source, expected = asset["source"], asset["sha256"]
            key = (source, expected)
            if key not in sources:
                data = subprocess.run(
                    ["gcloud", "storage", "cat", source], check=True, capture_output=True
                ).stdout
                actual = hashlib.sha256(data).hexdigest()
                if actual != expected:
                    raise ValueError(f"SHA-256 mismatch for {source}: {actual}")
                sources[key] = data
            output = staging / destination
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(sources[key])
        oracle_source = manifest["oracle_telemetry"]
        telemetry = subprocess.run(
            ["gcloud", "storage", "cat", oracle_source["source"]],
            check=True,
            capture_output=True,
        ).stdout
        if hashlib.sha256(telemetry).hexdigest() != oracle_source["sha256"]:
            raise ValueError("SHA-256 mismatch for historical oracle telemetry")
        marker = (
            "*** Add File: /media/user/data/agenthle/business_finance/"
            "internal_employee_agent_instance_1/base/output/results.json"
        )
        patches = []
        for record in telemetry.splitlines():
            attributes = json.loads(record).get("attributes", {})
            patch = attributes.get("arguments", "")
            if (
                attributes.get("tool_name") == "apply_patch"
                and attributes.get("success") == "true"
                and marker + "\n" in patch
            ):
                patches.append(patch)
        if len(patches) != 1:
            raise ValueError(f"Expected one successful oracle patch, found {len(patches)}")
        patch_lines = patches[0].splitlines()
        if patch_lines[:2] != ["*** Begin Patch", marker] or patch_lines[-1] != "*** End Patch":
            raise ValueError("Unexpected historical oracle patch structure")
        if any(not line.startswith("+") for line in patch_lines[2:-1]):
            raise ValueError("Unexpected historical oracle patch content")
        result = ("\n".join(line[1:] for line in patch_lines[2:-1]) + "\n").encode()
        if hashlib.sha256(result).hexdigest() != oracle_source["output_sha256"]:
            raise ValueError("SHA-256 mismatch for historical oracle output")
        json.loads(result)
        oracle = staging / "oracle/assets/results.json"
        oracle.parent.mkdir(parents=True)
        oracle.write_bytes(result)
        for root in roots:
            root.parent.mkdir(parents=True, exist_ok=True)
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
