"""Run the v1.1 verifier, including its input-integrity diagnostics."""

import contextlib
import io
import json
import math
import sys
from pathlib import Path
from ale_verify import write
import score

BASE = Path("/home/user/power_10kv_feeder_reliability_001/base")
REFERENCE = Path("assets/reliability_indices.normal-affine-v2.1.0.json")


def main():
    if not REFERENCE.is_file():
        raise RuntimeError("v1.1 verifier reference is missing")
    previous = sys.argv
    output = io.StringIO()
    try:
        sys.argv = [
            "score.py",
            "--agent",
            str(BASE / "output/reliability_indices.json"),
            "--ref",
            str(REFERENCE),
        ]
        with contextlib.redirect_stdout(output):
            exit_code = score.main()
    finally:
        sys.argv = previous
    payload = json.loads(output.getvalue())
    value = payload.get("score")
    if (
        exit_code
        or payload.get("status") not in {"ok", "candidate_error"}
        or (not isinstance(value, (int, float)))
        or isinstance(value, bool)
        or (not math.isfinite(value))
        or (not 0 <= value <= 1)
        or (type(payload.get("passed")) is not bool)
        or (not isinstance(payload.get("reason"), str))
        or (not isinstance(payload.get("issues"), list))
        or (payload["status"] == "candidate_error" and (value != 0 or payload["passed"]))
    ):
        raise RuntimeError(f"v1.1 verifier failed: {payload}")
    verification = {}
    verification["v1_1_score"] = {"score": float(value), "raw_value": payload}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
