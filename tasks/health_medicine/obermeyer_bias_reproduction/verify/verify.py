"""Apply the v1.1 cohort bias scoring contract."""

from pathlib import Path

from ale_verify import CheckResult, Verification
from score_outputs import score_output_bundle

ROOT = Path("/home/user/obermeyer_bias_reproduction/base")


def main():
    output = ROOT / "output"
    predictions = output / "full_predictions.csv"
    reference = Path("assets/reference_metrics.json")
    if not (predictions.is_file() or predictions.is_dir()):
        result = {"score": 0.0, "reason": "missing predictions"}
    else:
        analysis_data = ROOT / "input/analysis_data.csv"
        for name, path in (
            ("analysis_data_file", analysis_data),
            ("reference_metrics_file", reference),
        ):
            if not (path.is_file() or path.is_dir()):
                raise RuntimeError(
                    f"[obermeyer_bias_reproduction] evaluator-controlled {name} missing: {path}"
                )
        baseline = output / "baseline_analysis_report.md"
        revised = output / "revised_analysis_report.md"
        baseline_text = (
            baseline.read_text() if baseline.is_file() or baseline.is_dir() else ""
        )
        revised_text = (
            revised.read_text() if revised.is_file() or revised.is_dir() else ""
        )
        result = score_output_bundle(
            predictions_csv=predictions.read_text(),
            analysis_data_csv=analysis_data.read_text(),
            reference_metrics_json=reference.read_text(),
            baseline_report_md=baseline_text,
            revised_report_md=revised_text,
        ).to_dict()
    score = float(result["score"])
    try:
        check = CheckResult(score, raw_value=result)
    except ValueError as exc:
        # A candidate-controlled patient ID or column name can make the
        # original scorer's diagnostic exceed ALE's raw-value size limit.
        # The original still returns its score in that case.
        if not str(exc).startswith("raw_value exceeds "):
            raise
        check = CheckResult(score, raw_value={"diagnostics_truncated": True})
    verification = Verification()
    verification.check("v1_1_score", check)
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
