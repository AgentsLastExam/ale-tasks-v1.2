"""Rebuild the TCGA task inputs, R source closure, and private scorer fixture."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import py7zr


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def obtain(source: str, expected: str, output: Path, cached: Path | None = None) -> None:
    if cached is not None and cached.is_file():
        try:
            os.link(cached, output)
        except OSError:
            shutil.copyfile(cached, output)
    else:
        with output.open("wb") as destination:
            if source.startswith("gs://ale-data-public/v1.1/"):
                subprocess.run(["gcloud", "storage", "cat", source], check=True, stdout=destination)
            elif source.startswith(("https://packagemanager.posit.co/cran/", "https://bioconductor.posit.co/packages/")):
                with urllib.request.urlopen(source, timeout=120) as response:
                    shutil.copyfileobj(response, destination)
            else:
                raise ValueError(f"Unsupported asset source: {source}")
    if digest(output) != expected:
        raise ValueError(f"SHA-256 mismatch for {source}")


def make_oracle(reference: Path, output: Path) -> None:
    # Use the release's output examples for a private scorer fixture. Its
    # analysis.R is explicitly a scaffold, not a working analysis. The two
    # unreachable lines only exercise the scorer's workflow-presence checks.
    output.mkdir(parents=True)
    for name in ("analysis.R", "cohort.csv", "cox_results.json", "km_plot.png"):
        shutil.copyfile(reference / "reference_outputs" / name, output / name)
    with (output / "analysis.R").open("a") as stream:
        stream.write(
            "\n# Private scorer fixture only; this scaffold is not a runnable analysis.\n"
            "if (FALSE) { assay(se); write.csv(cohort, 'cohort.csv') }\n"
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
    if any(root.exists() for root in roots):
        raise FileExistsError("Refusing to overwrite existing Task assets")
    password = os.environ.get("ALE_REFERENCE_ARCHIVE_PASSWORD")
    if not password:
        raise ValueError("ALE_REFERENCE_ARCHIVE_PASSWORD is required")
    cache_setting = os.environ.get("ALE_V11_TCGA_PACKAGE_DIR")
    cache = Path(cache_setting).resolve() if cache_setting else None
    packages = json.loads((image / "r-packages.lock.json").read_text())["packages"]
    seen = set()
    for item in packages:
        name, version = item["name"], item["version"]
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9.]*", name) or not re.fullmatch(r"[0-9][A-Za-z0-9.\-]*", version):
            raise ValueError("Invalid R package identity")
        if name in seen or not re.fullmatch(r"[0-9a-f]{64}", item["sha256"]):
            raise ValueError("Duplicate R package or invalid SHA-256")
        seen.add(name)

    with tempfile.TemporaryDirectory(prefix="ale-tcga-assets-", dir=task) as directory:
        staging = Path(directory)
        visible, r_src = staging / "image/assets", staging / "image/assets/r-src"
        r_src.mkdir(parents=True)
        jobs = []
        with ThreadPoolExecutor(max_workers=2) as pool:
            for filename, sha256 in manifest["files"].items():
                path = Path(filename)
                if path.is_absolute() or ".." in path.parts or len(path.parts) != 2 or path.parts[0] not in {"input", "software"}:
                    raise ValueError("Unexpected release asset path")
                destination = visible / path
                destination.parent.mkdir(parents=True, exist_ok=True)
                jobs.append(pool.submit(obtain, f"{manifest['release_root']}/{filename}", sha256, destination))
            archive = staging / "reference.7z"
            jobs.append(pool.submit(obtain, f"{manifest['release_root']}/reference.7z", manifest["reference_archive_sha256"], archive))
            for item in packages:
                filename = f"{item['name']}_{item['version']}.tar.gz"
                jobs.append(pool.submit(obtain, item["source"], item["sha256"], r_src / filename, cache / filename if cache else None))
            for job in jobs:
                job.result()
        reference = staging / "reference"
        members = manifest["reference_members"]
        for member in members:
            path = Path(member)
            if path.is_absolute() or ".." in path.parts or len(path.parts) > 2:
                raise ValueError("Unexpected reference archive path")
        with py7zr.SevenZipFile(archive, mode="r", password=password) as archive_file:
            names = archive_file.getnames()
            if any(names.count(name) != 1 for name in members):
                raise ValueError("Missing or duplicate reference archive member")
            archive_file.extract(path=reference, targets=list(members))
        for member, sha256 in members.items():
            if digest(reference / member) != sha256:
                raise ValueError(f"SHA-256 mismatch for reference member {member}")
        verifier = staging / "verify/assets/reference"
        for member in ("evaluation_contract.json", "reference_outputs/cohort.csv", "reference_outputs/cox_results.json"):
            destination = verifier / member
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(reference / member, destination)
            destination.chmod(0o600)
        make_oracle(reference, staging / "oracle/assets")
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
