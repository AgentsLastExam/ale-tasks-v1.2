"""Apply the original v1.1 AWS cost optimization evaluator."""

from pathlib import Path

from ale_verify import CheckResult, Verification
from score_outputs import score_output_bundle

OUTPUT = Path("/home/user/cost_optimization_1/base/output")
REFERENCE = Path("assets")


def main() -> None:
    try:
        agent_report = (OUTPUT / "optimization_report.json").read_bytes()
        agent_summary = (OUTPUT / "savings_summary.csv").read_bytes()
        reference_report = (REFERENCE / "optimization_report.json").read_bytes()
        source_manifest = (REFERENCE / "source_manifest.json").read_bytes()
    except OSError:
        score = 0.0
        reason = "missing or unreadable input"
    else:
        result = score_output_bundle(
            agent_report_json=agent_report,
            agent_summary_csv=agent_summary,
            reference_report_json=reference_report,
            source_manifest_json=source_manifest,
        )
        score = float(result.score)
        reason = result.reason
    verification = Verification()
    verification.check("v1_1_score", CheckResult(score, raw_value={"reason": reason}))
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
