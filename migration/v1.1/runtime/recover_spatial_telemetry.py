#!/usr/bin/env python3
"""Recover the historical spatial-analysis scripts from pinned telemetry.

The caller supplies the private v1.1 telemetry file. Only five file patches are
applied; commands and other telemetry are never executed. The output directory
must not already exist. This does not run the scientific pipeline or establish
Docker/VM parity.
"""

import argparse
import ast
import hashlib
import json
import shutil
import subprocess
from pathlib import Path


TELEMETRY_SHA256 = "41b0d7b2b104a13a9df4fa7db1204e4b2373ccbd7609b7f2d1785119b931ffa9"
PILOT_SHA256 = "2749890c1ae0a4e93dc76bd7a4a3fb6bde2610ee1148ac4dba0dff09f009077f"
FULL_SHA256 = "5683d8f217afc930fa29391d3efcb45009458263d307dbb6ae60c18905bfd210"
CORRECTION_SHA256 = "28fc1d4a15ffa62995239f88d1028df1810e0ba679e7f6f0d0818155fa1006d2"
VALIDATOR_SHA256 = "2be8ff60f74c15c36627ffe06305e93d792b41f5ace8d1dcfb40be1181efc504"
PREFIX = "/media/user/data/agenthle/life_sciences/spatial_transcriptomics_spatial_domain_identification/base/output/"
ALLOWED = {"run_domains.py", "validate_outputs.py", "README.md"}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--telemetry", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--apply-patch", default="apply_patch", help="path to the Codex apply_patch executable")
    args = parser.parse_args()
    if args.telemetry.is_symlink() or not args.telemetry.is_file() or digest(args.telemetry) != TELEMETRY_SHA256:
        raise ValueError("Telemetry does not match the pinned historical file")
    if not shutil.which(args.apply_patch):
        raise ValueError("The apply_patch executable is unavailable")
    args.output_dir.mkdir(mode=0o700)
    work = args.output_dir.resolve() / "work"
    work.mkdir(mode=0o700)

    patches = []
    with args.telemetry.open(encoding="utf-8") as stream:
        for line in stream:
            attributes = json.loads(line).get("attributes", {})
            if attributes.get("event.name") != "codex.tool_result" or attributes.get("tool_name") != "apply_patch":
                continue
            cleaned = []
            for part in attributes["arguments"].splitlines(keepends=True):
                if part.startswith(("*** Add File: ", "*** Update File: ")):
                    prefix, path = part.rstrip("\n").split(": ", 1)
                    if not path.startswith(PREFIX) or path[len(PREFIX):] not in ALLOWED:
                        raise ValueError("Unexpected historical patch target")
                    part = f"{prefix}: {work / path[len(PREFIX):]}\n"
                elif part.startswith("*** ") and part.rstrip("\n") not in ("*** Begin Patch", "*** End Patch"):
                    raise ValueError("Unexpected historical patch operation")
                cleaned.append(part)
            patches.append("".join(cleaned))
    if len(patches) != 5:
        raise ValueError("Unexpected historical patch count")

    versions = {
        1: ("run_domains_pilot.py", PILOT_SHA256),
        3: ("run_domains_full.py", FULL_SHA256),
        5: ("run_domains_correction.py", CORRECTION_SHA256),
    }
    for index, patch in enumerate(patches, 1):
        subprocess.run([args.apply_patch], input=patch, text=True, check=True, capture_output=True)
        if index in versions:
            source = work / "run_domains.py"
            name, expected = versions[index]
            if digest(source) != expected:
                raise ValueError("Recovered script does not match its recorded hash")
            data = source.read_bytes()
            ast.parse(data, filename=source.name)
            target = args.output_dir / name
            target.write_bytes(data)
            target.chmod(0o600)
    validator = work / "validate_outputs.py"
    if digest(validator) != VALIDATOR_SHA256:
        raise ValueError("Recovered validator does not match its recorded hash")
    ast.parse(validator.read_bytes(), filename=validator.name)
    print("Recovered and hash-checked three script versions and the validator; no pipeline was run.")


if __name__ == "__main__":
    main()
