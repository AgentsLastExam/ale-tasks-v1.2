"""Apply the original v1.1 weighted NHANES evaluator."""

from pathlib import Path

from ale_verify import CheckResult, Verification
from score_outputs import score_output_bundle

OUTPUT = Path("/home/user/nhanes_confounder_sensitivity_analysis/base/output")
REFERENCE = Path("assets")


def main() -> None:
    score = 0.0
    reason = "missing or unreadable input"
    try:
        subset = "hpyl_nsaid_subset.csv"
        summary = "sensitivity_summary.csv"
        candidate_subset = (OUTPUT / subset).read_text()
        candidate_summary = (OUTPUT / summary).read_text()
        reference_subset = (REFERENCE / subset).read_text()
        reference_summary = (REFERENCE / summary).read_text()
    except Exception:
        pass
    else:
        result = score_output_bundle(
            candidate_subset_csv=candidate_subset,
            candidate_summary_csv=candidate_summary,
            reference_subset_csv=reference_subset,
            reference_summary_csv=reference_summary,
        )
        score = float(result.score)
        reason = result.reason
    verification = Verification()
    verification.check("v1_1_score", CheckResult(score, raw_value={"reason": reason}))
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
