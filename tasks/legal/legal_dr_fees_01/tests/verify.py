"""Score output/arbitration_fee_results.json against this verifier's own answer key.

A separate verifier reads only the collected deliverable. A delivery that is not a JSON document
scores 0 with the reason: no file, a directory, more than MAX_BYTES, bytes that are not UTF-8
(a UTF-8 byte-order mark is accepted, as in v1.1), or text json.loads rejects (log lines mixed
into the file, nesting past the parser's depth). Everything else goes to score_outputs, where a
bad field loses only its own points. An unusable answer key is a verifier error: it raises and no
reward is written.
"""

import json
from pathlib import Path

from orbit_verify import write
from score_outputs import load_key, score_submission

OUTPUT = Path("/media/user/data/agenthle/legal/legal_dr_fees_01/base/output/arbitration_fee_results.json")
KEY = Path("assets/answer_key.json")
MAX_BYTES = 5_000_000

key = load_key(json.loads(KEY.read_text(encoding="utf-8")))


def delivered():
    """(payload, None) for a JSON document at OUTPUT, else (None, why it is not one)."""
    if not OUTPUT.exists():
        return None, f"missing output: {OUTPUT}"
    if not OUTPUT.is_file():
        return None, f"not a regular file: {OUTPUT}"
    data = OUTPUT.read_bytes()
    if len(data) > MAX_BYTES:
        return None, f"output is {len(data)} bytes, over {MAX_BYTES}"
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        return None, f"output is not UTF-8: {exc}"
    try:
        return json.loads(text), None
    except (ValueError, RecursionError) as exc:
        return None, f"output is not JSON: {type(exc).__name__}: {str(exc)[:200]}"


payload, problem = delivered()
if problem:
    write({"reward": 0.0, "error": problem})
else:
    result = score_submission(payload, key)
    write({"reward": float(result.pop("score")), **result})
