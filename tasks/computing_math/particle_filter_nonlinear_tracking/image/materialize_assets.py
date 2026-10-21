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
            executable = asset.get("executable", False)
            if not isinstance(executable, bool):
                raise ValueError(f"Invalid executable flag for {destination}")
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
            output.chmod(0o755 if executable else 0o644)
        for root in roots:
            root.parent.mkdir(parents=True, exist_ok=True)
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
