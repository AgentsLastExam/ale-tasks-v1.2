"""Build and safely extract the pinned GLM release archives."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import tarfile
from pathlib import Path, PurePosixPath

IMAGE_SHA256 = "2859e561be830c380cdba6d6224b18b62a5f889e3464280d9aac1e915d8da8e5"
VERIFY_SHA256 = "b47549717a3d32482a61dc772f97f29e3ff0c660d9635c7ae5b36325a398c24c"
EXECUTABLES = frozenset({
    "software/glm", "software/run_glm_from_input.sh",
    "software/python_glm_env.sh", "software/bin/glm.bin",
})


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def expected_files(manifest: Path, kind: str) -> dict[str, str]:
    release = json.loads(manifest.read_text())
    if kind == "image":
        return release
    if kind == "verify":
        return {
            name.removeprefix("software/"): checksum
            for name, checksum in release.items()
            if name.startswith(("software/lib/", "software/python_pkgs/"))
        }
    raise ValueError("Unknown archive kind")


def safe_name(name: str) -> bool:
    path = PurePosixPath(name)
    return bool(name) and not path.is_absolute() and ".." not in path.parts and str(path) == name


def make_archive(root: Path, destination: Path, expected: dict[str, str], executables: frozenset[str], expected_sha: str, *, roots: tuple[str, ...]) -> None:
    actual = set()
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Archive root must be a real directory")
    for name in roots:
        if (root / name).is_symlink() or not (root / name).is_dir():
            raise ValueError("Archive source root must be a real directory")
    for directory, dirs, files in (item for name in roots for item in os.walk(root / name, followlinks=False)):
        for name in dirs + files:
            path = Path(directory) / name
            if path.is_symlink() or (not path.is_file() and not path.is_dir()):
                raise ValueError("Archive input must contain only files and directories")
        actual.update((Path(directory) / name).relative_to(root).as_posix() for name in files)
    if actual != expected.keys() or not executables <= actual:
        raise ValueError("Archive input file set mismatch")
    output = destination.open("xb")
    try:
        with output, tarfile.open(fileobj=output, mode="w", format=tarfile.PAX_FORMAT) as archive:
            for name in sorted(expected):
                if not safe_name(name):
                    raise ValueError("Unsafe archive path")
                source = root / name
                if digest(source) != expected[name]:
                    raise ValueError(f"Archive input SHA-256 mismatch: {name}")
                member = tarfile.TarInfo(name)
                member.size = source.stat().st_size
                member.mode = 0o755 if name in executables else 0o644
                member.uid = member.gid = member.mtime = 0
                member.uname = member.gname = ""
                with source.open("rb") as stream:
                    archive.addfile(member, stream)
        if digest(destination) != expected_sha:
            raise ValueError("Archive SHA-256 mismatch")
    except BaseException:
        destination.unlink(missing_ok=True)
        raise


def extract_archive(archive_path: Path, destination: Path, expected: dict[str, str], executables: frozenset[str], expected_sha: str) -> None:
    if archive_path.is_symlink() or not archive_path.is_file() or digest(archive_path) != expected_sha:
        raise ValueError("Archive SHA-256 mismatch")
    if destination.exists():
        raise FileExistsError("Refusing to overwrite extraction destination")
    destination.mkdir(parents=True)
    seen: set[str] = set()
    try:
        with tarfile.open(archive_path, mode="r:") as archive:
            for member in archive:
                name = member.name
                if not safe_name(name) or not member.isfile() or name in seen or name not in expected:
                    raise ValueError("Unsafe or unexpected archive member")
                mode = 0o755 if name in executables else 0o644
                if member.mode != mode:
                    raise ValueError("Archive member mode mismatch")
                target = destination / name
                target.parent.mkdir(parents=True, exist_ok=True)
                source = archive.extractfile(member)
                if source is None:
                    raise ValueError("Missing archive member content")
                with source, target.open("xb") as output:
                    shutil.copyfileobj(source, output, length=1024 * 1024)
                target.chmod(mode)
                if digest(target) != expected[name]:
                    raise ValueError("Archive member SHA-256 mismatch")
                seen.add(name)
        if seen != expected.keys():
            raise ValueError("Archive member file set mismatch")
    except BaseException:
        shutil.rmtree(destination)
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("image", "verify"))
    parser.add_argument("archive", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    extract_archive(args.archive, args.destination, expected_files(args.manifest, args.kind),
                    EXECUTABLES if args.kind == "image" else frozenset(),
                    IMAGE_SHA256 if args.kind == "image" else VERIFY_SHA256)


if __name__ == "__main__":
    main()
