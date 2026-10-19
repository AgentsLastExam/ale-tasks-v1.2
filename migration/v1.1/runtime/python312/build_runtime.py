"""Reproduce the frozen Python runtime archive from the v1.1 Linux VM.

Only the explicitly listed system files are read. The manifest does not include
task data, credentials, evaluator references or VM configuration.
"""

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
    manifest = json.loads(Path(__file__).with_name("runtime-files.json").read_text())
    root = args.vm_root.resolve(strict=True)
    if args.output.exists():
        raise FileExistsError(f"Refusing to overwrite {args.output}")

    entries = []
    for name, spec in sorted(manifest["files"].items()):
        path = PurePosixPath(name)
        if path.is_absolute() or ".." in path.parts:
            raise ValueError(f"Unsafe archive path: {name}")
        source = spec["vm_path"]
        if source is None:
            data = b""
        else:
            relative = PurePosixPath(source)
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError(f"Unsafe VM path: {source}")
            file = (root / relative).resolve(strict=True)
            if not file.is_relative_to(root) or not file.is_file():
                raise ValueError(f"Unexpected VM file: {source}")
            data = file.read_bytes()
        if hashlib.sha256(data).hexdigest() != spec["sha256"]:
            raise ValueError(f"VM file hash mismatch: {name}")
        entries.append((name, spec["mode"], data))

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("xb") as target:
        with gzip.GzipFile(fileobj=target, mode="wb", filename="", mtime=0) as zipped:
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
