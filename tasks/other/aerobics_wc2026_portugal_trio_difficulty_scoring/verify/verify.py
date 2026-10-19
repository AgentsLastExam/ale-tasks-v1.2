"""Score the workbook against the original v1.1 reference."""

from pathlib import Path

from score_outputs import score_workbook_bytes

from ale_verify import CheckResult, Verification

OUTPUT = Path(
    "/home/user/aerobics_wc2026_portugal_trio_difficulty_scoring/variant_1/output/difficulty_element_log.xlsx"
)
REFERENCE = Path("assets/difficulty_element_log.xlsx")


def main():
    if not OUTPUT.exists():
        result = {"score": 0.0, "reason": "missing workbook"}
    else:
        if not REFERENCE.exists():
            raise RuntimeError("evaluator-controlled reference workbook missing")
        result = score_workbook_bytes(OUTPUT.read_bytes(), REFERENCE.read_bytes())
    verification = Verification()
    verification.check("v1_1_score", CheckResult(float(result["score"]), raw_value=result))
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
