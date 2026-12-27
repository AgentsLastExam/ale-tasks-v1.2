"""Score output/reliability_indices.json with score_reliability.py against assets/reference.json.

A separate verifier reads only the collected deliverable. Anything that is not a regular file
holding a JSON object scores 0 with the reason: no file, a link, a FIFO or directory (opened
without following links or blocking), a file over 64 MB, bytes that are not UTF-8 JSON (a UTF-8
byte-order mark is accepted) or JSON Python cannot hold (an integer literal over 4300 digits,
nesting past the recursion limit). An unusable reference, or any other exception while scoring,
is a verifier error: it propagates and no reward is written.
"""

import json
import os
import stat
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))  # test.sh runs Python isolated (-I), which leaves this directory out

from orbit_verify import write  # noqa: E402
from score_reliability import score_submission, validate_reference  # noqa: E402

OUTPUT = Path(
    "/media/user/data/agenthle/engineering/power_10kv_feeder_reliability_001/base/output/reliability_indices.json"
)
MAX_BYTES = 64 * 1024 * 1024


def read_delivery(path: Path):
    """(parsed JSON, None) for a readable delivery, else (None, why it scores 0)."""
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return None, f"missing output: {path}"
    if not stat.S_ISREG(info.st_mode):
        return None, f"output is not a regular file (mode {stat.filemode(info.st_mode)})"
    if info.st_size > MAX_BYTES:
        return None, f"output is {info.st_size} bytes, more than {MAX_BYTES}"
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            return None, "output is not a regular file"
        data = handle.read(MAX_BYTES + 1)
    try:
        return json.loads(data.decode("utf-8-sig")), None
    except (ValueError, RecursionError) as exc:  # bad UTF-8 or JSON, an over-long integer, deep nesting
        return None, f"invalid JSON: {type(exc).__name__}: {str(exc)[:200]}"


reference = json.loads((HERE / "assets" / "reference.json").read_text(encoding="utf-8"))
validate_reference(reference)

delivery, problem = read_delivery(OUTPUT)
if problem is None and not isinstance(delivery, dict):
    problem = f"top-level JSON is {type(delivery).__name__}, not an object"
if problem is not None:
    write({"reward": 0.0, "error": problem})
else:
    try:
        report = score_submission(delivery, reference)
    except RecursionError:  # values nested close to the parser's limit
        write({"reward": 0.0, "error": "output nested too deeply to score"})
    else:
        write({"reward": min(1.0, max(0.0, float(report.pop("score")))), **report})
