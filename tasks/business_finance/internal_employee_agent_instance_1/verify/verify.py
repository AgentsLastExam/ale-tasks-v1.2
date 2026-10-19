"""Evaluate the conversation artifact with the unchanged v1.1 hidden suite."""

from pathlib import Path

from ale_verify import CheckResult, Verification
from run_hidden_suite import score_results

OUTPUT = Path("/home/user/internal_employee_agent_instance_1/base/output/results.json")
SUITE = Path("assets/test_suite.sh")


def main() -> None:
    try:
        result = score_results(OUTPUT, SUITE, threshold=0.90)
    except Exception:  # noqa: BLE001
        # The original evaluator returns zero if its scoring subprocess fails.
        result = {"score": 0.0}
    verification = Verification()
    verification.check("v1_1_score", CheckResult(float(result.get("score", 0.0))))
    for key in ("total", "passed", "failed", "pass_rate"):
        if key in result:
            verification.stat(key, float(result[key]))
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
