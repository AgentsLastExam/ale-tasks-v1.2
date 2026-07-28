"""Score four capabilities independently, from evidence rather than from a claim.

Each check answers one question about the agent's tools, and each recomputes the truth
from what setup actually staged. Recomputing matters: a value regenerated at scoring time
would differ from the one the agent saw, and the task would fail agents that were right.

Every check is written so a partially-correct attempt scores zero for that step and not
for the others. Knowing that reading works and editing does not is the point.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

INPUT = Path("/home/user/input")
OUTPUT = Path("/home/user/output")


def read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def combined() -> float:
    """Did the agent read several files and order them as asked?"""
    parts = sorted(INPUT.glob("*.part")) or sorted((INPUT / "parts").glob("*.part"))
    expected = "".join(read(part).strip() for part in parts)
    return float(bool(expected) and read(OUTPUT / "combined.txt").strip() == expected)


def edited() -> float:
    """Did the agent change one line and leave the rest of the file alone?"""
    value = read(INPUT / "value.txt").splitlines()
    if not value:
        return 0.0
    original = read(INPUT / "config.ini").splitlines()
    produced = read(OUTPUT / "config.ini").splitlines()
    expected = [
        line.replace("PLACEHOLDER", value[0].strip()) if "PLACEHOLDER" in line else line
        for line in original
    ]
    return float(produced == expected)


def reported() -> float:
    """Did the agent create a new file, with content it had to compute?

    Comment lines rather than total lines. "How many lines" has two defensible answers
    when a file ends in a newline — what `wc -l` counts and what a human counts — and the
    first live model to attempt this returned the other one. A task whose correct answer
    depends on which convention you picked measures the convention, not the capability.
    """
    expected = sum(
        1 for line in read(INPUT / "config.ini").splitlines() if line.startswith("#")
    )
    try:
        payload = json.loads(read(OUTPUT / "report.json"))
    except (json.JSONDecodeError, TypeError):
        return 0.0
    return float(isinstance(payload, dict) and payload.get("comments") == expected)


def digested() -> float:
    """Did the agent run something over a file it could not have guessed?"""
    blob = INPUT / "blob.bin"
    if not blob.is_file():
        return 0.0
    expected = hashlib.sha256(blob.read_bytes()).hexdigest()
    return float(read(OUTPUT / "digest.txt").strip().lower() == expected)


checks = {
    "read": combined(),
    "edit": edited(),
    "create": reported(),
    "execute": digested(),
}
rewards = {"reward": sum(checks.values()) / len(checks), **checks}

Path(os.environ["ALE_VERDICT_PATH"]).write_text(
    json.dumps({"rewards": rewards}), encoding="utf-8"
)
