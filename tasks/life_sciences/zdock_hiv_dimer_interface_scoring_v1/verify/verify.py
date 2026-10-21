"""Apply the original v1.1 ZDOCK interface scoring contract."""

from pathlib import Path

from score_zdock_interface import evaluate_files

from ale_verify import CheckResult, Verification

OUTPUT = Path(
    "/home/user/zdock_hiv_dimer_interface_scoring_v1/base/output/zdock_interface_scores.csv"
)
REFERENCE = Path("assets/zdock_v4_reference_output.csv")


def main() -> None:
    try:
        result = evaluate_files(OUTPUT, REFERENCE)
    except Exception:
        # The v1.1 evaluator converts scorer failures to a zero score.
        result = {"score": 0.0}
    verification = Verification()
    try:
        check = CheckResult(float(result["score"]), raw_value=result)
    except ValueError:
        # The original scorer includes candidate-controlled values in failures.
        # Bound diagnostic details without changing its score.
        failures = result.get("failures", [])
        summary = {
            "passed": result.get("passed", False),
            "failure_count": len(failures),
            "failure_sample": [failure[:512] for failure in failures[:3]],
            "diagnostics_truncated": True,
        }
        check = CheckResult(float(result["score"]), raw_value=summary)
    verification.check("v1_1_score", check)
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
