"""Recreate v1.1 simulation assets and the archived agent's source patches."""

from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import tarfile
import tempfile
import urllib.request
from pathlib import Path

import py7zr


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fetch(source: str, expected: str) -> bytes:
    if source.startswith("gs://"):
        data = subprocess.run(["gcloud", "storage", "cat", source], check=True, capture_output=True).stdout
    elif source.startswith("https://github.com/astral-sh/uv/releases/download/"):
        with urllib.request.urlopen(source, timeout=120) as response:
            data = response.read()
    else:
        raise ValueError(f"Unsupported asset source: {source}")
    if digest(data) != expected:
        raise ValueError(f"SHA-256 mismatch for {source}")
    return data


def historical_sources(telemetry: bytes, expected: dict[str, str]) -> dict[str, bytes]:
    prefix = (
        "/media/user/data/agenthle/computing_math/"
        "clustered_cyclic_code_circuit_level_simulation/base/output/source/"
    )
    files: dict[str, str] = {}
    for record in telemetry.splitlines():
        attributes = json.loads(record).get("attributes", {})
        patch = attributes.get("arguments", "")
        if not (
            attributes.get("tool_name") == "apply_patch"
            and attributes.get("success") == "true"
            and prefix in patch
        ):
            continue
        lines = patch.splitlines()
        if not lines or lines[0] != "*** Begin Patch":
            raise ValueError("Unexpected historical patch")
        index = 1
        while index < len(lines) and lines[index] != "*** End Patch":
            header = lines[index]
            if not header.startswith(("*** Add File: ", "*** Update File: ")):
                raise ValueError("Unexpected historical patch action")
            action, path = header[4:].split(": ", 1)
            if not path.startswith(prefix) or (name := path[len(prefix) :]) not in expected:
                raise ValueError(f"Unexpected historical source path: {path}")
            index += 1
            body = []
            while index < len(lines) and not lines[index].startswith(
                ("*** Add File: ", "*** Update File: ", "*** End Patch")
            ):
                body.append(lines[index])
                index += 1
            if action == "Add File":
                if name in files or any(not line.startswith("+") for line in body):
                    raise ValueError(f"Unexpected source creation: {name}")
                files[name] = "\n".join(line[1:] for line in body) + "\n"
                continue
            if name not in files:
                raise ValueError(f"Historical source not created: {name}")
            text = files[name]
            position = 0
            cursor = 0
            while cursor < len(body):
                if not body[cursor].startswith("@@"):
                    raise ValueError(f"Unexpected historical patch hunk: {name}")
                locator = body[cursor][2:].strip()
                cursor += 1
                if locator:
                    position = text.find(locator, position)
                    if position < 0:
                        raise ValueError(f"Historical patch locator missing: {name}")
                hunk = []
                while cursor < len(body) and not body[cursor].startswith("@@"):
                    hunk.append(body[cursor])
                    cursor += 1
                if not hunk:
                    continue
                if any(not line.startswith((" ", "+", "-")) for line in hunk):
                    raise ValueError(f"Unexpected historical patch content: {name}")
                before = "\n".join(line[1:] for line in hunk if line.startswith((" ", "-"))) + "\n"
                after = "\n".join(line[1:] for line in hunk if line.startswith((" ", "+"))) + "\n"
                position = text.find(before, position)
                if position < 0:
                    raise ValueError(f"Historical patch context missing: {name}")
                text = text[:position] + after + text[position + len(before) :]
                position += len(after)
            files[name] = text
    if set(files) != set(expected):
        raise ValueError("Historical source file set does not match the manifest")
    result = {name: content.encode() for name, content in files.items()}
    if any(digest(data) != expected[name] for name, data in result.items()):
        raise ValueError("Historical source digest mismatch")
    return result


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
    historical = manifest["historical_sources"]
    reconstructed = historical_sources(
        fetch(historical["source"], historical["sha256"]), historical["files"]
    )
    with tempfile.TemporaryDirectory(prefix="ale-qec-assets-", dir=task) as directory:
        staging = Path(directory)
        members: dict[tuple[str, str], bytes] = {}
        for asset in assets:
            destination = Path(asset["destination"])
            if (
                destination.is_absolute()
                or ".." in destination.parts
                or len(destination.parts) < 3
                or destination.parts[0] not in {"image", "verify", "oracle"}
                or destination.parts[1] != "assets"
            ):
                raise ValueError(f"Unsafe asset destination: {destination}")
            source = asset["source"]
            data = sources[(source, asset["sha256"])]
            if asset.get("format") == "tar.gz":
                with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
                    member = archive.getmember(asset["member"])
                    if not member.isfile() or (stream := archive.extractfile(member)) is None:
                        raise ValueError("Unexpected uv archive member")
                    data = stream.read()
            elif asset.get("format") == "7z":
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
            if "output_sha256" in asset and digest(data) != asset["output_sha256"]:
                raise ValueError(f"SHA-256 mismatch for extracted member from {source}")
            output = staging / destination
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(data)
            if "mode" in asset:
                mode = asset["mode"]
                if type(mode) is not int or not 0 <= mode <= 0o777:
                    raise ValueError(f"Invalid asset mode: {destination}")
                output.chmod(mode)
        for name, data in reconstructed.items():
            output = staging / "oracle/assets/solution/source" / name
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(data)
        # v1.1 setup overwrites the bucket's stale description with the task prompt.
        description = (task / "instruction.md").read_bytes()
        if digest(description) != manifest["runtime_description_sha256"]:
            raise ValueError("Runtime task description differs from the checked instruction")
        (staging / "image/assets/input/task_description.txt").write_bytes(description)
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
