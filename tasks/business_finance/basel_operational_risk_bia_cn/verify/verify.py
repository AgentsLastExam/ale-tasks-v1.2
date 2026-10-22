"""Apply the unchanged v1.1 Basel scorer to the submitted outputs."""

from pathlib import Path
from score_outputs import score
from ale_verify import write

OUTPUT = Path("/home/user/basel_operational_risk_bia_cn/base/output")
REFERENCE = Path("assets")
REQUIRED_REFERENCES = ("gold_classified_events.csv", "gold_capital_calculation.json")


def main() -> None:
    verification = {}
    required = (REFERENCE, *(REFERENCE / name for name in REQUIRED_REFERENCES))
    if any((not (path.is_file() or path.is_dir()) for path in required)):
        verification["v1_1_score"] = {"score": 0.0}
    else:
        try:
            report = score(OUTPUT, REFERENCE)
        except Exception as exc:
            verification["v1_1_score"] = {"score": 0.0, "diagnostic": str(exc)[:1000]}
        else:
            verification["v1_1_score"] = {"score": report["score"]}
            for name in ("category_accuracy", "business_line_accuracy", "loss_amount_accuracy"):
                if name in report:
                    verification.setdefault("measurements", {})[name] = float(report[name])
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
