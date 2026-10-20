#!/usr/bin/env python3
"""Reconstruct the Windows verifier runtime from pinned upstream releases.

This stages public third-party dependencies only; it does not create the task's
oracle or make the Windows VM image. Run on a machine with Python 3 and an
Internet connection, directing the cache and output to a large filesystem.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import stat
import tempfile
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath


SOURCES = {
    "numpy-2.2.6-cp312-cp312-win_amd64.whl": (
        "https://files.pythonhosted.org/packages/36/fa/8c9210162ca1b88529ab76b41ba02d433fd54fecaf6feb70ef9f124683f1/numpy-2.2.6-cp312-cp312-win_amd64.whl",
        "c1f9540be57940698ed329904db803cf7a402f3fc200bfe599334c9bd84a40b2",
    ),
    "opencv_python_headless-4.12.0.88-cp37-abi3-win_amd64.whl": (
        "https://files.pythonhosted.org/packages/f2/35/0858e9e71b36948eafbc5e835874b63e515179dc3b742cbe3d76bc683439/opencv_python_headless-4.12.0.88-cp37-abi3-win_amd64.whl",
        "86b413bdd6c6bf497832e346cd5371995de148e579b9774f8eba686dee3f5528",
    ),
    "ffmpeg-9.0.2-essentials_build.zip": (
        "https://www.gyan.dev/ffmpeg/builds/packages/ffmpeg-9.0.2-essentials_build.zip",
        "60f467265b1e312373dbcd92200c2618a74850f98d3d078e94296bb3fa2047ba",
    ),
}


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def get_source(name: str, cache: Path, existing: Path | None = None) -> Path:
    url, expected = SOURCES[name]
    path = existing or cache / name
    if path.exists():
        if not path.is_file() or file_sha256(path) != expected:
            raise ValueError(f"incorrect cached source: {path}")
        return path
    if existing is not None:
        raise FileNotFoundError(existing)
    cache.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=cache, prefix=".download-", delete=False) as out:
            temporary = Path(out.name)
            with urllib.request.urlopen(url, timeout=120) as response:
                shutil.copyfileobj(response, out, length=1024 * 1024)
        if file_sha256(temporary) != expected:
            raise ValueError(f"download hash mismatch for {name}")
        os.replace(temporary, path)
        return path
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def safe_members(archive: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    """Reject archive paths that could escape or collide on Windows."""
    result = []
    seen: set[str] = set()
    for item in archive.infolist():
        if item.is_dir():
            continue
        name = item.filename
        parts = PurePosixPath(name).parts
        if (
            not name
            or name.startswith("/")
            or "\\" in name
            or ":" in name
            or any(part in (".", "..", "") for part in name.split("/"))
        ):
            raise ValueError(f"unsafe archive path: {name!r}")
        if not parts:
            raise ValueError("empty archive path")
        mode = item.external_attr >> 16
        if stat.S_IFMT(mode) not in (0, stat.S_IFREG):
            raise ValueError(f"non-regular archive member: {name!r}")
        key = name.casefold()
        if key in seen:
            raise ValueError(f"duplicate archive path: {name!r}")
        seen.add(key)
        result.append(item)
    return result


def write_member(output: zipfile.ZipFile, name: str, source) -> None:
    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    info.create_system = 3
    info.external_attr = (stat.S_IFREG | 0o644) << 16
    with output.open(info, "w", force_zip64=True) as destination:
        shutil.copyfileobj(source, destination, length=1024 * 1024)


def create_archives(numpy: Path, opencv: Path, ffmpeg: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    # Produce complete archives beside their target so a failure cannot leave a
    # partially written output archive. Contents and metadata are deterministic
    # for the same Python/zlib versions.
    with tempfile.TemporaryDirectory(prefix=".runtime-", dir=destination) as tmp:
        tmpdir = Path(tmp)
        with zipfile.ZipFile(tmpdir / "python_pkgs.zip", "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as out:
            names: set[str] = set()
            for wheel in (numpy, opencv):
                with zipfile.ZipFile(wheel) as source:
                    for item in sorted(safe_members(source), key=lambda x: x.filename):
                        name = "python_pkgs/" + item.filename
                        if name.casefold() in names:
                            raise ValueError(f"wheel path collision: {name}")
                        names.add(name.casefold())
                        with source.open(item) as member:
                            write_member(out, name, member)
        with zipfile.ZipFile(ffmpeg) as source, zipfile.ZipFile(
            tmpdir / "ffprobe.zip", "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6
        ) as out:
            available = {item.filename: item for item in safe_members(source)}
            prefix = "ffmpeg-9.0.2-essentials_build/"
            for original, target in (
                (prefix + "bin/ffprobe.exe", "bin/ffprobe.exe"),
                (prefix + "LICENSE", "licenses/ffmpeg/LICENSE"),
                (prefix + "README.txt", "licenses/ffmpeg/README.txt"),
            ):
                with source.open(available[original]) as member:
                    write_member(out, target, member)
        for name in ("python_pkgs.zip", "ffprobe.zip"):
            os.replace(tmpdir / name, destination / name)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--ffmpeg-archive", type=Path, help="reuse an existing archive after hash verification")
    args = parser.parse_args()
    numpy, opencv, ffmpeg = SOURCES
    create_archives(
        get_source(numpy, args.cache_dir),
        get_source(opencv, args.cache_dir),
        get_source(ffmpeg, args.cache_dir, args.ffmpeg_archive),
        args.output_dir,
    )
    for name in ("python_pkgs.zip", "ffprobe.zip"):
        path = args.output_dir / name
        print(f"{file_sha256(path)}  {path}")


if __name__ == "__main__":
    main()
