"""Evaluate the conversation artifact with the unchanged v1.1 hidden suite."""

from pathlib import Path
from ale_verify import write
from run_hidden_suite import score_results

OUTPUT = Path("/home/user/internal_employee_agent_instance_1/base/output/results.json")
SUITE = Path("assets/test_suite.sh")


def main() -> None:
    try:
        result = score_results(OUTPUT, SUITE, threshold=0.9)
    except Exception:
        result = {"score": 0.0}
    verification = {}
    verification["v1_1_score"] = {"score": float(result.get("score", 0.0))}
    for key in ("total", "passed", "failed", "pass_rate"):
        if key in result:
            verification.setdefault("measurements", {})[key] = float(result[key])
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
