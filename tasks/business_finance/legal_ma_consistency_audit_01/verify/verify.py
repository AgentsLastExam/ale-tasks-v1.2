"""Apply the unchanged v1.1 M&A report scorer."""

import json
from pathlib import Path

from score_audit_report import score_report_text

from ale_verify import CheckResult, Verification

OUTPUT = Path("/home/user/legal_ma_consistency_audit_01/base/output/audit_report.md")
REFERENCE = Path("assets/gold_findings.json")


def main() -> None:
    score = 0.0
    if OUTPUT.exists() and REFERENCE.exists():
        try:
            result = score_report_text(
                report_text=OUTPUT.read_bytes().decode("utf-8", errors="replace"),
                reference_payload=json.loads(
                    REFERENCE.read_bytes().decode("utf-8", errors="replace")
                ),
            )
            score = float(result.get("score", 0.0))
        except Exception:
            # Match the original evaluator's handling of unreadable or invalid inputs.
            score = 0.0
    verification = Verification()
    verification.check("v1_1_score", CheckResult(score))
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
