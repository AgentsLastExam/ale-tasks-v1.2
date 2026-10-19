"""Run the original v1.1 SEC filing scorer against the submitted output."""

import contextlib
from pathlib import Path

from score_outputs import score_outputs

from ale_verify import CheckResult, Verification

OUTPUT = Path("/home/user/sec_10k_financial_parsing/base/output")
REFERENCE = Path("assets")


def main() -> None:
    required = (
        REFERENCE / "ground_truth",
        REFERENCE / "raw_text_baselines",
        REFERENCE / "qa_ground_truth.json",
        REFERENCE / "validation_manifest.json",
        REFERENCE / "cross_validation_expectations.json",
    )
    payload = {}
    if all(path.exists() for path in required):
        # v1.1 returns zero when the scorer process fails.
        with contextlib.suppress(Exception):
            payload = score_outputs(
                OUTPUT / "extractions",
                REFERENCE / "ground_truth",
                OUTPUT / "raw_extractions",
                REFERENCE / "raw_text_baselines",
                OUTPUT / "qa_answers.json",
                REFERENCE / "qa_ground_truth.json",
                OUTPUT / "run2_extractions",
                REFERENCE / "validation_manifest.json",
                REFERENCE / "cross_validation_expectations.json",
            )

    verification = Verification()
    verification.check("v1_1_score", CheckResult(float(payload.get("score", 0.0))))
    for name, value in payload.get("component_scores", {}).items():
        verification.stat(name, float(value))
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
