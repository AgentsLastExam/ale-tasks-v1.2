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
        historical = manifest["oracle_telemetry"]
        telemetry = subprocess.run(
            ["gcloud", "storage", "cat", historical["source"]],
            check=True,
            capture_output=True,
        ).stdout
        if hashlib.sha256(telemetry).hexdigest() != historical["sha256"]:
            raise ValueError("SHA-256 mismatch for historical telemetry")
        solver_path = (
            "/media/user/data/agenthle/computing_math/"
            "cfr_game_theory_equilibrium/base/output/solve.py"
        )
        patches = []
        for record in telemetry.splitlines():
            attributes = json.loads(record).get("attributes", {})
            patch = attributes.get("arguments", "")
            if (
                attributes.get("tool_name") == "apply_patch"
                and attributes.get("success") == "true"
                and solver_path in patch
                and "*** Delete File:" not in patch
            ):
                patches.append(patch.splitlines())
        if len(patches) != 2:
            raise ValueError(f"Expected two historical solver patches, found {len(patches)}")
        create, update = patches
        if (
            create[:2] != ["*** Begin Patch", f"*** Add File: {solver_path}"]
            or create[-1] != "*** End Patch"
            or any(not line.startswith("+") for line in create[2:-1])
            or update[:3] != ["*** Begin Patch", f"*** Update File: {solver_path}", "@@"]
        ):
            raise ValueError("Unexpected historical solver patch structure")
        source = "\n".join(line[1:] for line in create[2:-1]) + "\n"
        end = next((i for i, line in enumerate(update[3:], 3) if line.startswith("*** ")), None)
        if end is None:
            raise ValueError("Historical solver patch is incomplete")
        hunk = update[3:end]
        if any(not line.startswith((" ", "+", "-")) for line in hunk):
            raise ValueError("Unexpected historical solver patch content")
        before = "\n".join(line[1:] for line in hunk if line.startswith((" ", "-"))) + "\n"
        after = "\n".join(line[1:] for line in hunk if line.startswith((" ", "+"))) + "\n"
        if source.count(before) != 1:
            raise ValueError("Historical solver patch context does not match uniquely")
        source = source.replace(before, after)
        if hashlib.sha256(source.encode()).hexdigest() != historical["solver_sha256"]:
            raise ValueError("SHA-256 mismatch for historical solver")
        oracle = staging / "oracle/assets"
        oracle.mkdir(parents=True)
        solver = oracle / "solve.py"
        solver.write_text(source)
        # Replay locally with the Task's pinned NumPy dependency.
        subprocess.run(
            [
                "uv", "run", "--python", "3.12", "--no-project", "--with", "numpy==1.26.4",
                "python", str(solver),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        generated = oracle / "results.json"
        output_sha256 = hashlib.sha256(generated.read_bytes()).hexdigest()
        if output_sha256 != historical["reproduced_output_sha256"]:
            raise ValueError("Historical solver output differs from the verified reproduction")
        solver.unlink()
        for root in roots:
            root.parent.mkdir(parents=True, exist_ok=True)
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
