import json
"""Apply the original v1.1 ZDOCK interface scoring contract."""

from pathlib import Path
from score_zdock_interface import evaluate_files
from ale_verify import write

OUTPUT = Path(
    "/home/user/zdock_hiv_dimer_interface_scoring_v1/base/output/zdock_interface_scores.csv"
)
REFERENCE = Path("assets/zdock_v4_reference_output.csv")


def main() -> None:
    try:
        result = evaluate_files(OUTPUT, REFERENCE)
    except Exception:
        result = {"score": 0.0}
    verification = {}
    try:
        json.dumps(result, allow_nan=False)
        check = {"score": float(result["score"]), "raw_value": result}
    except ValueError:
        failures = result.get("failures", [])
        summary = {
            "passed": result.get("passed", False),
            "failure_count": len(failures),
            "failure_sample": [failure[:512] for failure in failures[:3]],
            "diagnostics_truncated": True,
        }
        check = {"score": float(result["score"]), "raw_value": summary}
    verification["v1_1_score"] = check
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
