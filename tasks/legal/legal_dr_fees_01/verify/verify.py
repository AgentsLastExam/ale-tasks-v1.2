"""Apply the unchanged v1.1 arbitration-fee scorer."""

import json
from pathlib import Path

from ale_verify import CheckResult, Verification
from score_outputs import score_submission

OUTPUT = Path("/home/user/legal_dr_fees_01/base/output/arbitration_fee_results.json")
REFERENCE = Path("assets/answer_key.json")


def main() -> None:
    score = 0.0
    if OUTPUT.exists() and REFERENCE.exists():
        try:
            payload = json.loads(OUTPUT.read_bytes().decode("utf-8-sig"))
            json.loads(REFERENCE.read_bytes().decode("utf-8-sig"))
            score = float(score_submission(payload).get("score", 0.0))
        except Exception:
            # The original evaluator returns zero for malformed JSON or scoring errors.
            score = 0.0
    verification = Verification()
    verification.check("v1_1_score", CheckResult(score))
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
