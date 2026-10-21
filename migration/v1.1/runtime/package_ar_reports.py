"""Create and verify a deterministic ZIP of manifest-verified PDF reports."""

import argparse
import hashlib
import json
import os
import re
import stat
import unicodedata
import zipfile
from pathlib import Path

CHUNK = 1024 * 1024
RESERVED = re.compile(r"^(CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(?:\..*)?$", re.I)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key!r}")
        result[key] = value
    return result


def validate_name(name):
    # ZIP member names are flat; Win32 also reserves these characters and
    # device basenames, and truncates trailing dots/spaces.
    if (
        not isinstance(name, str)
        or not name.lower().endswith(".pdf")
        or len(name.encode("utf-16-le")) // 2 > 255
        or name.endswith((".", " "))
        or any(ord(c) < 32 or ord(c) == 127 or c in '<>:"/\\|?*' for c in name)
        or RESERVED.fullmatch(name)
    ):
        raise ValueError(f"unsafe Windows filename: {name!r}")


def load_manifest(path):
    manifest = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    if not isinstance(manifest, dict) or not manifest:
        raise ValueError("manifest must be a nonempty filename mapping")
    names = set()
    for name, info in manifest.items():
        validate_name(name)
        collision_key = unicodedata.normalize("NFKC", name).upper()
        if collision_key in names:
            raise ValueError(f"Windows filename collision: {name!r}")
        names.add(collision_key)
        if (
            not isinstance(info, dict)
            or type(info.get("size")) is not int
            or info["size"] < 5
            or not isinstance(info.get("hash"), str)
            or not re.fullmatch(r"[0-9a-fA-F]{32}", info["hash"])
        ):
            raise ValueError(f"invalid size or MD5: {name!r}")
    return manifest


def check_stream(stream, info, destination=None):
    digest = hashlib.md5(usedforsecurity=False)
    length = 0
    first = True
    while data := stream.read(CHUNK):
        if first and not data.startswith(b"%PDF-"):
            raise ValueError("missing PDF signature")
        first = False
        length += len(data)
        digest.update(data)
        if destination is not None:
            destination.write(data)
    if length != info["size"] or digest.hexdigest() != info["hash"].lower():
        raise ValueError("size or MD5 mismatch")


class Utf8ZipInfo(zipfile.ZipInfo):
    def _encodeFilenameFlags(self):
        return self.filename.encode("utf-8"), self.flag_bits | 0x800


def package(manifest_path, download_dir, output):
    manifest = load_manifest(manifest_path)
    if not download_dir.is_dir() or download_dir.is_symlink():
        raise ValueError("download directory must be a directory, not a symlink")
    if output.resolve().is_relative_to(download_dir.resolve()):
        raise ValueError("output ZIP must be outside the download directory")
    entries = list(download_dir.iterdir())
    if {p.name for p in entries} != set(manifest):
        raise ValueError("download directory does not exactly match manifest")
    if any(not p.is_file() or p.is_symlink() for p in entries):
        raise ValueError("download entries must be regular files without symlinks")

    created = False
    try:
        with output.open("xb") as raw:
            created = True
            with zipfile.ZipFile(raw, "w", compression=zipfile.ZIP_STORED) as archive:
                for name in sorted(manifest):
                    fd = os.open(download_dir / name, os.O_RDONLY | os.O_NOFOLLOW)
                    with os.fdopen(fd, "rb") as source:
                        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
                            raise ValueError(f"not a regular file: {name!r}")
                        info = Utf8ZipInfo(name, (1980, 1, 1, 0, 0, 0))
                        info.create_system = 3
                        info.external_attr = 0o100644 << 16
                        info.compress_type = zipfile.ZIP_STORED
                        info.file_size = manifest[name]["size"]
                        with archive.open(info, "w", force_zip64=info.file_size >= zipfile.ZIP64_LIMIT) as target:
                            check_stream(source, manifest[name], target)
        with zipfile.ZipFile(output) as archive:
            infos = archive.infolist()
            if [info.filename for info in infos] != sorted(manifest):
                raise ValueError("archive member list mismatch")
            for info in infos:
                if info.compress_type != zipfile.ZIP_STORED or not info.flag_bits & 0x800:
                    raise ValueError("archive encoding or compression mismatch")
                with archive.open(info) as source:
                    check_stream(source, manifest[info.filename])
        digest = hashlib.sha256()
        with output.open("rb") as stream:
            for block in iter(lambda: stream.read(CHUNK), b""):
                digest.update(block)
    except BaseException:
        if created:
            output.unlink(missing_ok=True)
        raise
    print(f"verified {len(manifest)} PDFs; ZIP bytes={output.stat().st_size}; SHA-256={digest.hexdigest()}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("download_dir", type=Path)
    parser.add_argument("output_zip", type=Path)
    args = parser.parse_args()
    package(args.manifest, args.download_dir, args.output_zip)


if __name__ == "__main__":
    main()
