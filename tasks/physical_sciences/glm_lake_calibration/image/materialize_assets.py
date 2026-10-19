"""Rebuild GLM inputs, native dependencies, protected metrics and oracle."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request
from pathlib import Path

import py7zr

RELEASE = "gs://ale-data-public/v1.1/physical_sciences/glm_lake_calibration/base/"
UV_URL = "https://github.com/astral-sh/uv/releases/download/0.11.3/uv-x86_64-unknown-linux-gnu.tar.gz"
GFORTRAN_URL = (
    "https://launchpad.net/ubuntu/+archive/primary/+files/"
    "libgfortran5_12.3.0-1ubuntu1~22.04_amd64.deb"
)
UV_ARCHIVE_SHA256 = "c0f3236f146e55472663cfbcc9be3042a9f1092275bbe3fe2a56a6cbfd3da5ce"
UV_SHA256 = "fa5fc652fa5ed5b44fa8e7dda507f27975c02f59643787fd8ab4bf36f1ba7438"
GFORTRAN_PACKAGE_SHA256 = (
    "50324667be9bbb34b193c4dd26c1f28b31c3aa70bb2b499b9a3e6fd379a11aeb"
)
GFORTRAN_SHA256 = "df5d6f8dc7eea6df004d1db6c4bdaf480391f0fff6e1fb71c94b2461685518e9"
REFERENCE_SHA256 = "cea842df35c9e576356b106111b92266838c3e0a453bb61bb26dcab7ff4d4815"
METRICS_SHA256 = "70e7296b9ac36158e8d342005d796d031d6ae20c19ee4a9625ec7f7033e03ce7"
ORACLE_SHA256 = "b8055c08e83d9a82c920dd891aeccd0c9702e51fa2f5a29bc572863b8925e8e2"


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def download(url: str, target: Path, sha256: str) -> None:
    with (
        urllib.request.urlopen(url, timeout=120) as source,
        target.open("wb") as output,
    ):
        shutil.copyfileobj(source, output, length=1024 * 1024)
    if digest(target) != sha256:
        raise ValueError(f"SHA-256 mismatch for {url}")


def link_or_copy(source: str, target: str) -> str:
    """Reuse immutable staged dependencies when the filesystem allows it."""
    try:
        os.link(source, target)
    except OSError:
        return shutil.copy2(source, target)
    return target


def main() -> None:
    image = Path(__file__).resolve().parent
    task = image.parent
    roots = [task / stage / "assets" for stage in ("image", "verify", "oracle")]
    if any(root.exists() for root in roots):
        raise FileExistsError("Refusing to overwrite existing task assets")
    password = os.environ.get("ALE_REFERENCE_ARCHIVE_PASSWORD")
    if not password:
        raise ValueError("ALE_REFERENCE_ARCHIVE_PASSWORD is required")
    expected = json.loads((image / "release-file-sha256.json").read_text())
    if len(expected) != 5327:
        raise ValueError("Unexpected release file count")
    for name in expected:
        path = Path(name)
        if (
            path.is_absolute()
            or ".." in path.parts
            or path.parts[0]
            not in {
                "input",
                "software",
            }
        ):
            raise ValueError(f"Unsafe release path: {name}")

    with tempfile.TemporaryDirectory(prefix=".glm-assets-", dir=task) as directory:
        staging = Path(directory)
        image_assets = staging / "image/assets"
        verify_assets = staging / "verify/assets"
        oracle_assets = staging / "oracle/assets"
        for root in (image_assets, verify_assets, oracle_assets):
            root.mkdir(parents=True)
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
            for root in (image_assets / "input", image_assets / "software")
            for path in root.rglob("*")
            if path.is_file()
        }
        if actual != expected.keys():
            raise ValueError("Release contains missing or unexpected files")
        for name, sha256 in expected.items():
            if digest(image_assets / name) != sha256:
                raise ValueError(f"SHA-256 mismatch for {name}")
        for relative in (
            "software/glm",
            "software/run_glm_from_input.sh",
            "software/python_glm_env.sh",
            "software/bin/glm.bin",
        ):
            (image_assets / relative).chmod(0o755)
        for name in ("lib", "python_pkgs"):
            shutil.copytree(
                image_assets / "software" / name,
                verify_assets / name,
                copy_function=link_or_copy,
            )

        print("Downloading uv and original libgfortran", flush=True)
        uv_archive = staging / "uv.tar.gz"
        download(UV_URL, uv_archive, UV_ARCHIVE_SHA256)
        with tarfile.open(uv_archive, "r:gz") as archive:
            member = archive.getmember("uv-x86_64-unknown-linux-gnu/uv")
            stream = archive.extractfile(member) if member.isfile() else None
            if stream is None:
                raise ValueError("Missing uv binary")
            with stream, (image_assets / "uv").open("wb") as output:
                shutil.copyfileobj(stream, output, length=1024 * 1024)
        if digest(image_assets / "uv") != UV_SHA256:
            raise ValueError("uv binary SHA-256 mismatch")
        (image_assets / "uv").chmod(0o755)
        package = staging / "libgfortran.deb"
        download(GFORTRAN_URL, package, GFORTRAN_PACKAGE_SHA256)
        package_dir = staging / "libgfortran"
        subprocess.run(
            ["dpkg-deb", "--extract", str(package), str(package_dir)], check=True
        )
        library = package_dir / "usr/lib/x86_64-linux-gnu/libgfortran.so.5.0.0"
        if digest(library) != GFORTRAN_SHA256:
            raise ValueError("libgfortran SHA-256 mismatch")
        for root in (image_assets, verify_assets):
            shutil.copyfile(library, root / "libgfortran.so.5")

        print("Downloading protected reference", flush=True)
        reference = staging / "reference.7z"
        with reference.open("wb") as output:
            subprocess.run(
                ["gcloud", "storage", "cat", RELEASE + "reference.7z"],
                stdout=output,
                check=True,
            )
        if digest(reference) != REFERENCE_SHA256:
            raise ValueError("Reference archive SHA-256 mismatch")
        targets = {"fixture_metrics.json", "reference_glm3.nml"}
        with py7zr.SevenZipFile(reference, password=password) as archive:
            if not targets.issubset(archive.getnames()):
                raise ValueError("Missing protected reference files")
            archive.extract(path=staging / "reference", targets=list(targets))
        for name, root, sha256 in (
            ("fixture_metrics.json", verify_assets, METRICS_SHA256),
            ("reference_glm3.nml", oracle_assets, ORACLE_SHA256),
        ):
            source = staging / "reference" / name
            if digest(source) != sha256:
                raise ValueError(f"Reference SHA-256 mismatch: {name}")
            shutil.copyfile(source, root / name)
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
