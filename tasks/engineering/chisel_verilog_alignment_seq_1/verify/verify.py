"""Apply the unmodified v1.1 Chisel source-location scorer."""

import json
from pathlib import Path
from ale_verify import write
from score import _score

OUTPUT = Path("/home/user/chisel_verilog_alignment_seq_1/base/output/answer.json")
REFERENCE = Path("assets/answer.json")


def main():
    try:
        actual_bytes = OUTPUT.read_bytes()
        reference_bytes = REFERENCE.read_bytes()
    except Exception:
        score = 0.0
    else:
        try:
            actual = json.loads(actual_bytes)
            reference = json.loads(reference_bytes)
        except (json.JSONDecodeError, ValueError):
            score = 0.0
        else:
            score = _score(actual, reference)
    verification = {}
    verification["v1_1_score"] = {"score": score}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
