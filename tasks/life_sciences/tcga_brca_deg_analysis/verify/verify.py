"""Apply the original v1.1 TCGA-BRCA differential-expression evaluator."""

import contextlib
from pathlib import Path
from ale_verify import write
from score_outputs import REQUIRED_FILES, score_submission

OUTPUT = Path("/home/user/tcga_brca_deg_analysis/base/output")
REFERENCE = Path("assets")


def main() -> None:
    score = 0.0
    reason = "missing or unreadable output"
    with contextlib.suppress(Exception):
        outputs = {name: (OUTPUT / name).read_bytes() for name in REQUIRED_FILES}
        result = score_submission(
            outputs,
            reference_truth_csv=(REFERENCE / "truth_breast_degs.csv").read_bytes(),
            gold_deg_results_all_csv=(REFERENCE / "deg_results_all.csv").read_bytes(),
        )
        score = float(result.score)
        reason = "; ".join(result.failures) if result.failures else "pass"
    verification = {}
    check = {"score": score, "raw_value": {"reason": reason}}
    verification["v1_1_score"] = check
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
