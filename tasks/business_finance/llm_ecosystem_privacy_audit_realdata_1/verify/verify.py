"""Run the original v1.1 privacy audit scoring functions."""

import json
from pathlib import Path
from ale_verify import write
from score_outputs import score_submission

OUTPUT = Path("/home/user/llm_ecosystem_privacy_audit_realdata_1/base/output")
REFERENCE = Path("assets")


def main() -> None:
    score = 0.0
    report = {}
    try:
        report = score_submission(
            json.loads((OUTPUT / "policy_violations.json").read_bytes().decode("utf-8")),
            json.loads(
                (REFERENCE / "policy_violations_reference.json").read_bytes().decode("utf-8")
            ),
            (OUTPUT / "cross_domain_exposure_report.csv").read_bytes().decode("utf-8"),
            (REFERENCE / "cross_domain_exposure_reference.csv").read_bytes().decode("utf-8"),
        )
        score = float(report["overall_score"])
    except Exception:
        score = 0.0
    verification = {}
    verification["v1_1_score"] = {"score": score, "raw_value": report}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
