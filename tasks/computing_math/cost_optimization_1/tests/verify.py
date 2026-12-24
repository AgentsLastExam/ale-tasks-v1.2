"""Score the two deliverables against assets/expected.json (rules in score_outputs.py).

A separate verifier receives only the declared artifacts. Each is read only as a regular file
below real directories (lstat, O_NOFOLLOW, O_NONBLOCK) of at most 2 MiB: a link, FIFO or device,
or a larger file counts as missing. v1.1 decrypted its reference into the agent's VM before
reading the outputs with a call that followed links, so output files linked to ../reference/
scored 1.0. A missing or malformed expected.json is a verifier error.
"""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

from orbit_verify import write
from score_outputs import score_bundle

TASK = Path("/media/user/data/agenthle/computing_math/cost_optimization_1/base")
OUTPUT = TASK / "output"
CAP = 2 << 20


def real_dir(path: Path) -> bool:
    current = TASK
    for part in path.relative_to(TASK).parts:
        current = current / part
        try:
            if not stat.S_ISDIR(os.lstat(current).st_mode):
                return False
        except OSError:
            return False
    return True


def read_regular(path: Path) -> bytes | None:
    if not real_dir(path.parent):
        return None
    try:
        info = os.lstat(path)
    except OSError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_size > CAP:
        return None
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return None
    with os.fdopen(fd, "rb") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            return None
        data = handle.read(CAP + 1)
    return data if len(data) <= CAP else None


def main():
    expected = json.loads(Path("assets/expected.json").read_text(encoding="utf-8"))
    result = score_bundle(read_regular(OUTPUT / "optimization_report.json"),
                          read_regular(OUTPUT / "savings_summary.csv"), expected)
    write(result)


if __name__ == '__main__':
    main()
