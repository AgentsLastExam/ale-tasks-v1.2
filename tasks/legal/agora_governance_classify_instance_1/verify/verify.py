"""Apply the original v1.1 AGORA classification evaluator."""

import contextlib
from pathlib import Path

from ale_verify import CheckResult, Verification
from score_outputs import score_output_file

OUTPUT = Path("/home/user/agora_governance_classify_instance_1/base/output/agent_output.json")


def main() -> None:
    score = 0.0
    with contextlib.suppress(Exception):
        result = score_output_file(
            OUTPUT, Path("assets/ground_truth_FINAL.json"), Path("assets/document_texts.json")
        )
        score = float(result.get("score", 0.0))
    verification = Verification()
    verification.check("v1_1_score", CheckResult(score))
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
