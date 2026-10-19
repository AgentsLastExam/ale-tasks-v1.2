"""Apply the unchanged v1.1 Basel scorer to the submitted outputs."""

from pathlib import Path

from score_outputs import score

from ale_verify import CheckResult, Verification

OUTPUT = Path("/home/user/basel_operational_risk_bia_cn/base/output")
REFERENCE = Path("assets")
REQUIRED_REFERENCES = ("gold_classified_events.csv", "gold_capital_calculation.json")


def main() -> None:
    verification = Verification()
    required = (REFERENCE, *(REFERENCE / name for name in REQUIRED_REFERENCES))
    if any(not (path.is_file() or path.is_dir()) for path in required):
        # The original evaluator returns zero if a reference path is absent.
        verification.check("v1_1_score", CheckResult(0.0))
    else:
        try:
            report = score(OUTPUT, REFERENCE)
        except Exception as exc:
            # The original evaluator returns zero if its scorer exits unsuccessfully.
            verification.check("v1_1_score", CheckResult(0.0, diagnostic=str(exc)[:1000]))
        else:
            verification.check("v1_1_score", CheckResult(report["score"]))
            for name in ("category_accuracy", "business_line_accuracy", "loss_amount_accuracy"):
                if name in report:
                    verification.stat(name, float(report[name]))
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
