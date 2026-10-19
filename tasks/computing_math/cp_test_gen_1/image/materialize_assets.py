"""Recreate the original CP task inputs, judge, and historical generator."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

import py7zr


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fetch(source: str, expected: str) -> bytes:
    if not source.startswith("gs://"):
        raise ValueError(f"Unsupported asset source: {source}")
    data = subprocess.run(["gcloud", "storage", "cat", source], check=True, capture_output=True).stdout
    if digest(data) != expected:
        raise ValueError(f"SHA-256 mismatch for {source}")
    return data


def historical_generator(telemetry: bytes, expected: str) -> bytes:
    solver_path = "/media/user/data/agenthle/computing_math/cp_test_gen_1/default/output/gen.cpp"
    patches = []
    for record in telemetry.splitlines():
        attributes = json.loads(record).get("attributes", {})
        patch = attributes.get("arguments", "")
        if (
            attributes.get("tool_name") == "apply_patch"
            and attributes.get("success") == "true"
            and solver_path in patch
        ):
            patches.append(patch.splitlines())
    if len(patches) != 2:
        raise ValueError(f"Expected two historical generator patches, found {len(patches)}")
    create, update = patches
    if (
        create[:2] != ["*** Begin Patch", f"*** Add File: {solver_path}"]
        or create[-1] != "*** End Patch"
        or any(not line.startswith("+") for line in create[2:-1])
        or update[:3] != ["*** Begin Patch", f"*** Update File: {solver_path}", "@@"]
    ):
        raise ValueError("Unexpected historical generator patch structure")
    source = "\n".join(line[1:] for line in create[2:-1]) + "\n"
    end = next((i for i, line in enumerate(update[3:], 3) if line.startswith("*** ")), None)
    if end is None:
        raise ValueError("Historical generator patch is incomplete")
    hunk = update[3:end]
    if any(not line.startswith((" ", "+", "-")) for line in hunk):
        raise ValueError("Unexpected historical generator patch content")
    before = "\n".join(line[1:] for line in hunk if line.startswith((" ", "-"))) + "\n"
    after = "\n".join(line[1:] for line in hunk if line.startswith((" ", "+"))) + "\n"
    if source.count(before) != 1:
        raise ValueError("Historical generator patch context does not match uniquely")
    data = source.replace(before, after).encode()
    if digest(data) != expected:
        raise ValueError("SHA-256 mismatch for historical generator")
    return data


def main() -> None:
    task = Path(__file__).resolve().parents[1]
    manifest = json.loads((Path(__file__).parent / "asset-sources.json").read_text())
    if manifest.get("version") != 1:
        raise ValueError("Unsupported asset source manifest")
    roots = {task / stage / "assets" for stage in ("image", "verify", "oracle")}
    if any(root.exists() for root in roots):
        raise FileExistsError("Refusing to overwrite existing Task assets")
    password = os.environ.get("ALE_REFERENCE_ARCHIVE_PASSWORD")
    if not password:
        raise ValueError("ALE_REFERENCE_ARCHIVE_PASSWORD is required")
    assets = manifest["assets"]
    sources = {
        key: fetch(*key)
        for key in sorted({(asset["source"], asset["sha256"]) for asset in assets})
    }
    historical = manifest["historical_generator"]
    generator = historical_generator(
        fetch(historical["source"], historical["sha256"]), historical["output_sha256"]
    )
    with tempfile.TemporaryDirectory(prefix="ale-cp-assets-", dir=task) as directory:
        staging = Path(directory)
        members: dict[tuple[str, str], bytes] = {}
        for asset in assets:
            destination = Path(asset["destination"])
            if (
                destination.is_absolute()
                or ".." in destination.parts
                or len(destination.parts) < 3
                or destination.parts[0] not in {"image", "verify"}
                or destination.parts[1] != "assets"
            ):
                raise ValueError(f"Unsafe asset destination: {destination}")
            source = asset["source"]
            data = sources[(source, asset["sha256"])]
            if "member" in asset:
                member = asset["member"]
                if Path(member).name != member:
                    raise ValueError("Unexpected reference archive member")
                if (source, member) not in members:
                    archive_path = staging / "reference.7z"
                    archive_path.write_bytes(data)
                    with py7zr.SevenZipFile(archive_path, mode="r", password=password) as archive:
                        if member not in archive.getnames():
                            raise ValueError(f"Missing reference archive member: {member}")
                        archive.extract(path=staging / "reference", targets=[member])
                    members[(source, member)] = (staging / "reference" / member).read_bytes()
                data = members[(source, member)]
                if digest(data) != asset["output_sha256"]:
                    raise ValueError(f"SHA-256 mismatch for reference member {member}")
            output = staging / destination
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(data)
        oracle = staging / "oracle/assets/gen.cpp"
        oracle.parent.mkdir(parents=True)
        oracle.write_bytes(generator)
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
