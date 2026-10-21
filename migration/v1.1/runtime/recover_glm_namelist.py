#!/usr/bin/env python3
"""Reconstruct the historical GLM agent's final namelist from private records.

The complete best namelist was printed in the transcript. A recorded diff and
the agent's final patch identify the remaining change. The inferred bytes cannot
be compared with an independently retained final file. This tool checks the
record hashes and never executes a command or code from the trajectory.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path


TELEMETRY_SHA256 = "a9e54190a9fb14e1bd005f586c3693c857efdb09fd0e783b7dd1904dc1b89eb6"
TRANSCRIPT_SHA256 = "55101ea3fc36d8d00310711273066fd6949f21d8ba8408ed957d0e246d692e3c"
BEST_SHA256 = "b8dce160460253b0791678f7b0388eeee0fa9c69f7a506fcccd9bdf1f017d588"
DIFF_SHA256 = "246a312ad4be63bfd808d570af4e469f6db235244864402c7082d94118799a0f"
PATCH_SHA256 = "1302cd0b017f2c7406e298a0ad11b4d0912dc2bcf9267d684638c465174a715d"
RESULT_SHA256 = "f49c093b173af736a955792546a572053448477895616a73d3e8045adbf4aeae"


def file_digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def text_digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--telemetry", required=True, type=Path)
    parser.add_argument("--transcript", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path, help="new private namelist file")
    args = parser.parse_args()
    for path, expected in ((args.telemetry, TELEMETRY_SHA256), (args.transcript, TRANSCRIPT_SHA256)):
        if path.is_symlink() or not path.is_file() or file_digest(path) != expected:
            raise ValueError("Historical record does not match its pinned hash")

    best = []
    with args.transcript.open(encoding="utf-8") as stream:
        for line in stream:
            item = json.loads(line).get("item", {})
            output = item.get("aggregated_output", "")
            if item.get("exit_code") == 0 and text_digest(output) == BEST_SHA256:
                best.append(output)
    if len(best) != 1:
        raise ValueError("Expected one complete historical best namelist")

    diffs, patches = [], []
    with args.telemetry.open(encoding="utf-8") as stream:
        for line in stream:
            entry = json.loads(line).get("attributes", {})
            if entry.get("event.name") != "codex.tool_result" or not entry.get("success"):
                continue
            if entry.get("tool_name") == "exec_command" and text_digest(entry.get("output", "")) == DIFF_SHA256:
                diffs.append(entry["output"])
            if entry.get("tool_name") == "apply_patch" and text_digest(entry.get("arguments", "")) == PATCH_SHA256:
                patches.append(entry["arguments"])
    if len(diffs) != 1 or len(patches) != 1:
        raise ValueError("Expected the recorded diff and final namelist patch")
    changes = [line for line in diffs[0].splitlines() if line.startswith(("-   ", "+   "))]
    if changes != ["-   wind_factor = 0.95", "+   wind_factor = 0.97",
                   "-   snow_albedo_factor = 1.2", "+   snow_albedo_factor = 1.3"]:
        raise ValueError("Historical best/current differences changed")
    # The final recorded patch changed those two values back to the printed
    # best, and changed nsave from 24 to 8. Preserve all other printed bytes.
    data = best[0].encode("utf-8")
    old, new = b"   nsave = 24", b"   nsave = 8"
    if data.count(old) != 1:
        raise ValueError("Unexpected nsave in best namelist")
    data = data.replace(old, new)
    if hashlib.sha256(data).hexdigest() != RESULT_SHA256:
        raise ValueError("Reconstructed namelist hash does not match")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(args.output, flags, 0o600), "wb") as stream:
        stream.write(data)
    print("Reconstructed the historical namelist; no trajectory commands were run.")


if __name__ == "__main__":
    main()
