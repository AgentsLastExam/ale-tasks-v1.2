"""Rebuild GLM inputs, native dependencies, protected metrics and oracle."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path

import py7zr

from archive_tools import IMAGE_SHA256, VERIFY_SHA256, make_archive

RELEASE = "gs://ale-data-public/v1.1/physical_sciences/glm_lake_calibration/base/"
GFORTRAN_URL = (
    "https://launchpad.net/ubuntu/+archive/primary/+files/"
    "libgfortran5_12.3.0-1ubuntu1~22.04_amd64.deb"
)
GFORTRAN_PACKAGE_SHA256 = (
    "50324667be9bbb34b193c4dd26c1f28b31c3aa70bb2b499b9a3e6fd379a11aeb"
)
GFORTRAN_SHA256 = "df5d6f8dc7eea6df004d1db6c4bdaf480391f0fff6e1fb71c94b2461685518e9"
REFERENCE_SHA256 = "cea842df35c9e576356b106111b92266838c3e0a453bb61bb26dcab7ff4d4815"
METRICS_SHA256 = "70e7296b9ac36158e8d342005d796d031d6ae20c19ee4a9625ec7f7033e03ce7"
ORACLE_SHA256 = "b8055c08e83d9a82c920dd891aeccd0c9702e51fa2f5a29bc572863b8925e8e2"
EXECUTABLES = frozenset(
    {
        "software/glm",
        "software/run_glm_from_input.sh",
        "software/python_glm_env.sh",
        "software/bin/glm.bin",
    }
)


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


def copy_verified(source: Path, target: Path, expected: str) -> None:
    """Reuse a local archive only after checking the bytes copied to staging."""
    if source.is_symlink() or not source.is_file():
        raise ValueError("Local archive must be a regular, non-symlink file")
    checksum = hashlib.sha256()
    output = target.open("xb")
    try:
        with output, source.open("rb") as input_file:
            before = os.fstat(input_file.fileno())
            for block in iter(lambda: input_file.read(1024 * 1024), b""):
                checksum.update(block)
                output.write(block)
            after = os.fstat(input_file.fileno())
        if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
            after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns
        ):
            raise ValueError("Local archive changed while being copied")
        if checksum.hexdigest() != expected:
            raise ValueError("Local archive SHA-256 mismatch")
    except BaseException:
        target.unlink(missing_ok=True)
        raise


def link_or_copy(source: str, target: str) -> str:
    """Reuse immutable staged dependencies when the filesystem allows it."""
    try:
        os.link(source, target)
    except OSError:
        return shutil.copy2(source, target)
    return target


def materialize_release(source: Path, destination: Path, expected: dict, *, hardlink: bool) -> None:
    """Verify a local release tree before copying or explicitly hard-linking it."""
    for root_name in ("input", "software"):
        root = source / root_name
        if root.is_symlink() or not root.is_dir():
            raise ValueError(f"Release directory missing or linked: {root_name}")
    actual = set()
    for root_name in ("input", "software"):
        for directory, dirs, files in os.walk(source / root_name, followlinks=False):
            for name in dirs + files:
                path = Path(directory) / name
                if path.is_symlink():
                    raise ValueError(f"Release contains symbolic link: {path}")
                if not path.is_dir() and not path.is_file():
                    raise ValueError(f"Release contains special file: {path}")
            actual.update((Path(directory) / name).relative_to(source).as_posix() for name in files)
    if actual != expected.keys():
        raise ValueError("Release contains missing or unexpected files")
    for name, sha256 in expected.items():
        if digest(source / name) != sha256:
            raise ValueError(f"SHA-256 mismatch for {name}")
    if hardlink and any((source / name).stat().st_dev != destination.stat().st_dev for name in expected if name not in EXECUTABLES):
        raise OSError("Hard-link mode requires all release files and the destination on the same filesystem")
    for name in expected:
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if hardlink and name not in EXECUTABLES:
            os.link(source / name, target)
        else:
            shutil.copy2(source / name, target)
        if digest(target) != expected[name]:
            raise ValueError(f"SHA-256 mismatch after materializing {name}")
    for name in EXECUTABLES:
        (destination / name).chmod(0o755)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release-tree", type=Path, help="local release root containing input/ and software/")
    parser.add_argument("--hardlink", action="store_true", help="hard-link release files except the four files whose modes are set")
    parser.add_argument("--libgfortran-package", type=Path, help="reuse the hash-pinned Ubuntu package")
    parser.add_argument("--reference-archive", type=Path, help="reuse the hash-pinned encrypted reference archive")
    args = parser.parse_args()
    if args.hardlink and args.release_tree is None:
        parser.error("--hardlink requires --release-tree")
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
        if args.hardlink and args.release_tree.stat().st_dev != image_assets.stat().st_dev:
            raise OSError("Hard-link mode requires the source and destination on the same filesystem")
        if args.release_tree is not None:
            materialize_release(args.release_tree, image_assets, expected, hardlink=args.hardlink)
        else:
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
            for relative in EXECUTABLES:
                (image_assets / relative).chmod(0o755)
        for name in ("lib", "python_pkgs"):
            shutil.copytree(
                image_assets / "software" / name,
                verify_assets / name,
                copy_function=link_or_copy,
            )

        package = staging / "libgfortran.deb"
        if args.libgfortran_package:
            print("Checking local libgfortran package", flush=True)
            copy_verified(args.libgfortran_package, package, GFORTRAN_PACKAGE_SHA256)
        else:
            print("Downloading original libgfortran", flush=True)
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

        reference = staging / "reference.7z"
        if args.reference_archive:
            print("Checking local protected reference", flush=True)
            copy_verified(args.reference_archive, reference, REFERENCE_SHA256)
        else:
            print("Downloading protected reference", flush=True)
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
        # Archive only the public release tree; private references remain in
        # their existing verifier/oracle stages.
        make_archive(image_assets, staging / "release.tar", expected, EXECUTABLES, IMAGE_SHA256, roots=("input", "software"))
        verify_expected = {
            name.removeprefix("software/"): sha256
            for name, sha256 in expected.items()
            if name.startswith(("software/lib/", "software/python_pkgs/"))
        }
        make_archive(verify_assets, staging / "runtime.tar", verify_expected, frozenset(), VERIFY_SHA256, roots=("lib", "python_pkgs"))
        for name in ("input", "software"):
            shutil.rmtree(image_assets / name)
        for name in ("lib", "python_pkgs"):
            shutil.rmtree(verify_assets / name)
        os.replace(staging / "release.tar", image_assets / "release.tar")
        os.replace(staging / "runtime.tar", verify_assets / "runtime.tar")
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
