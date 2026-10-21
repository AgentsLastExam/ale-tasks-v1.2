#!/usr/bin/env python3
"""Build the finance verifier's Python 3.12 Windows runtime from pinned wheels.

Download the exact wheels listed below from PyPI independently. This tool is
offline: it verifies their complete SHA-256 hashes before reading their members.
The output contains wheel files under python_pkgs/, without installer-generated
scripts or metadata. Existing outputs are never overwritten.
"""

import argparse
import hashlib
import shutil
import stat
import zipfile
from pathlib import Path, PurePosixPath


WHEELS = {
    "numpy-2.5.4-cp312-cp312-win_amd64.whl": "a7b1b6353e36a7e50de2973a38d705c88ee93adcf120673cee7f45a4a3fa223a",
    "pandas-2.3.3-cp312-cp312-win_amd64.whl": "a16dcec078a01eeef8ee61bf64074b4e524a2a3f4b3be9326420cabe59c4778b",
    "pytz-2026.5-py2.py3-none-any.whl": "e658af3757f9e26a9d25dd2aff38335acd92bc9104f890a894b2c1ba28311b03",
    "tzdata-2026.5-py2.py3-none-any.whl": "b683bd1b6659ddcd810ff02ad09ba821d4bf1065072805063eb35c49617905ac",
    "python_dateutil-2.9.0.post0-py2.py3-none-any.whl": "a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427",
    "openpyxl-3.1.5-py2.py3-none-any.whl": "5282c12b107bffeef825f4617dc029afaf41d0ea60823bbb665ef3079dc79de2",
    "six-1.17.0-py2.py3-none-any.whl": "4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274",
    "et_xmlfile-2.0.0-py3-none-any.whl": "7a91720bc756843502c3b7504c77b8fe44217c85c537d85037f0f536151b2caa",
}


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build(wheel_dir, output):
    for name, expected in WHEELS.items():
        if sha256_file(wheel_dir / name) != expected:
            raise ValueError(f"SHA-256 mismatch: {name}")

    # Store rather than deflate: the output is independent of zlib versions.
    # Fail if the caller chooses an existing file, including a dangling link.
    created = False
    try:
        with output.open("xb") as stream:
            created = True
            with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_STORED) as result:
                seen = set()
                for name in sorted(WHEELS):
                    with zipfile.ZipFile(wheel_dir / name) as wheel:
                        for info in sorted(wheel.infolist(), key=lambda item: item.filename):
                            if info.is_dir():
                                continue
                            path = PurePosixPath(info.filename)
                            mode = info.external_attr >> 16
                            if (not info.filename or "\\" in info.filename or ":" in info.filename
                                    or path.is_absolute() or any(p in (".", "..") for p in info.filename.split("/"))
                                    or stat.S_ISLNK(mode) or (stat.S_IFMT(mode) not in (0, stat.S_IFREG))):
                                raise ValueError(f"unsafe wheel member: {info.filename}")
                            key = info.filename.casefold()
                            if key in seen:
                                raise ValueError(f"duplicate wheel member: {info.filename}")
                            seen.add(key)
                            target = zipfile.ZipInfo("python_pkgs/" + info.filename, (1980, 1, 1, 0, 0, 0))
                            target.create_system = 3
                            target.external_attr = (stat.S_IFREG | 0o644) << 16
                            target.compress_type = zipfile.ZIP_STORED
                            with wheel.open(info) as source, result.open(target, "w") as destination:
                                shutil.copyfileobj(source, destination, length=1024 * 1024)
    except BaseException:
        if created:
            output.unlink(missing_ok=True)
        raise
    return sha256_file(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(build(args.wheel_dir, args.output))


if __name__ == "__main__":
    main()
