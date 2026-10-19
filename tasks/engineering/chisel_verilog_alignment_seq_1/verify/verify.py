"""Apply the unmodified v1.1 Chisel source-location scorer."""
import json
from pathlib import Path

from ale_verify import CheckResult, Verification
from score import _score

OUTPUT = Path('/home/user/chisel_verilog_alignment_seq_1/base/output/answer.json')
REFERENCE = Path('assets/answer.json')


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
    verification = Verification()
    verification.check('v1_1_score', CheckResult(score))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
