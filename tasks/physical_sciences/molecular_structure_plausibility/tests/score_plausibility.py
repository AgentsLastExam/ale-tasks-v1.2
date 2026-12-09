"""Score problematic_structures.txt: v1.1's filename-set Jaccard, read safely.

v1.1's rule (scripts/score_molecular_structure_plausibility.py at 2e91edd), kept:
- a missing or zero-byte answer, or one larger than 20,000 bytes, scores 0;
- every match of ``[A-Za-z0-9_.-]+\\.xyz`` anywhere in the text counts as a listed file, so
  bullets, extra columns, paths, CRLF line ends, duplicates and order do not matter;
- any listed name that is not one of the 54 input files scores 0, and so does a text that lists
  none;
- otherwise the reward is |listed ∩ key| / |listed ∪ key| against the six-name key.

Changed from v1.1:
- the allowed names are the 54 of assets/input_files.json, not a listing of the agent-writable
  input folder at scoring time;
- the text is decoded by its byte-order mark (UTF-8, UTF-16 or UTF-32, either byte order), and as
  UTF-8 otherwise, invalid bytes replaced; v1.1 read UTF-16 as UTF-8 and found no names;
- the answer must be a regular file: a link, FIFO or directory scores 0 and is never opened
  through the link (ALE does not collect links; this holds for any copy that would).
"""

from __future__ import annotations

import codecs
import json
import os
import re
import stat
from pathlib import Path
from typing import Any

FILENAME_RE = re.compile(r"[A-Za-z0-9_.-]+\.xyz")
MAX_BYTES = 20_000
# Longest mark first: UTF-32-LE's starts with UTF-16-LE's.
BOMS = (
    (codecs.BOM_UTF32_LE, "utf-32"),
    (codecs.BOM_UTF32_BE, "utf-32"),
    (codecs.BOM_UTF8, "utf-8-sig"),
    (codecs.BOM_UTF16_LE, "utf-16"),
    (codecs.BOM_UTF16_BE, "utf-16"),
)


def decode(data: bytes) -> tuple[str, str]:
    for mark, codec in BOMS:
        if data.startswith(mark):
            return data.decode(codec, errors="replace"), codec
    return data.decode("utf-8", errors="replace"), "utf-8"


def parse_filename_set(text: str) -> set[str]:
    return set(FILENAME_RE.findall(text))


def read_answer(path: Path) -> tuple[bytes | None, str]:
    """The answer's bytes, or None and why it scores 0."""
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return None, "missing_output"
    if not stat.S_ISREG(info.st_mode):
        return None, "not_a_regular_file"
    if info.st_size <= 0:
        return None, "empty_output"
    if info.st_size > MAX_BYTES:
        return None, "output_too_large"
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            return None, "not_a_regular_file"
        data = handle.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        return None, "output_too_large"
    return data, ""


def score(answer: Path, key_file: Path, inputs_file: Path) -> dict[str, Any]:
    key = parse_filename_set(key_file.read_text(encoding="utf-8"))
    allowed = set(json.loads(inputs_file.read_text(encoding="utf-8"))["xyz_files"])
    if len(key) != 6 or not key <= allowed or len(allowed) != 54:
        raise ValueError("reference assets are inconsistent")
    data, reason = read_answer(answer)
    if data is None:
        return {"reward": 0.0, "reason": reason}
    text, encoding = decode(data)
    names = parse_filename_set(text)
    unknown = sorted(names - allowed)
    if unknown:
        return {"reward": 0.0, "reason": "unknown_filenames", "encoding": encoding, "unknown": unknown[:20]}
    if not names:
        return {"reward": 0.0, "reason": "no_filenames", "encoding": encoding}
    intersection, union = len(names & key), len(names | key)
    return {
        "reward": intersection / union,
        "reason": "exact_match" if intersection == union else "partial_match",
        "encoding": encoding,
        "intersection": intersection,
        "union": union,
        "listed": len(names),
        "missing": sorted(key - names),
        "extra": sorted(names - key),
    }
