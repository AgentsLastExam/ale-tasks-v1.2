"""Reproduce the mask task's qualified R runtime from the v1.1 Linux VM."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import tarfile
from pathlib import Path, PurePosixPath


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("vm_root", type=Path, help="read-only root of the v1.1 Linux VM")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    root = args.vm_root.resolve(strict=True)
    manifest = json.loads(Path(__file__).with_name("runtime-files.json").read_text())
    if manifest.get("version") != 1:
        raise ValueError("Unsupported runtime manifest")
    if args.output.exists():
        raise FileExistsError(f"Refusing to overwrite {args.output}")

    entries = []
    for name, spec in sorted(manifest["files"].items()):
        target = PurePosixPath(name)
        source = PurePosixPath(spec["source"])
        if (target.is_absolute() or source.is_absolute() or not target.parts
                or not source.parts or ".." in target.parts or ".." in source.parts):
            raise ValueError(f"Unsafe runtime path: {name}")
        path = (root / source).resolve(strict=True)
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError(f"Runtime source escapes VM or is not a file: {source}")
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != spec["sha256"]:
            raise ValueError(f"Runtime source SHA-256 mismatch: {source}")
        if not isinstance(spec["mode"], int) or spec["mode"] & ~0o755:
            raise ValueError(f"Unsafe runtime mode: {name}")
        entries.append((name, spec["mode"], data))

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("xb") as destination:
        with gzip.GzipFile(fileobj=destination, mode="wb", filename="", mtime=0) as zipped:
            with tarfile.open(fileobj=zipped, mode="w", format=tarfile.PAX_FORMAT) as archive:
                for name, mode, data in entries:
                    info = tarfile.TarInfo(name)
                    info.size = len(data)
                    info.mode = mode
                    info.uid = info.gid = 0
                    info.uname = info.gname = "root"
                    info.mtime = 0
                    archive.addfile(info, io.BytesIO(data))
    print(f"Wrote {args.output}: {hashlib.sha256(args.output.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
