"""Run the original v1.1 SEC filing scorer against the submitted output."""

import contextlib
from pathlib import Path
from score_outputs import score_outputs
from ale_verify import write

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
    if all((path.exists() for path in required)):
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
    verification = {}
    verification["v1_1_score"] = {"score": float(payload.get("score", 0.0))}
    for name, value in payload.get("component_scores", {}).items():
        verification.setdefault("measurements", {})[name] = float(value)
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
