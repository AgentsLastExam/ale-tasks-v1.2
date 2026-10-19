"""Apply the original v1.1 base-variant CRF mapping evaluator."""

import contextlib
from pathlib import Path

from ale_verify import CheckResult, Verification
from score_outputs import score_mapping_csv

OUTPUT = Path("/home/user/crf_sdtm_mapping_1/base/output/cm_mapping.csv")


def main() -> None:
    score = 0.0
    with contextlib.suppress(Exception):
        result = score_mapping_csv(
            OUTPUT.read_text(), Path("assets/cm_mapping.csv").read_text(), variant="base"
        )
        score = float(result.score)
    verification = Verification()
    verification.check("v1_1_score", CheckResult(score))
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
