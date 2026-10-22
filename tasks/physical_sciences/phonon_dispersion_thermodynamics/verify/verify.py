import json
"""Apply the original v1.1 numerical comparison to the submitted files."""

from pathlib import Path
from ale_verify import write
from verify_outputs import evaluate_output_tree

OUTPUT = Path("/home/user/phonon_dispersion_thermodynamics/base/output")
REFERENCE = Path("assets/reference")


def main():
    try:
        result = evaluate_output_tree(OUTPUT, REFERENCE)
    except Exception as exc:
        result = {"score": 0.0, "passed": False, "failures": [str(exc)]}
    verification = {}
    try:
        json.dumps(result, allow_nan=False)
        check = {"score": result["score"], "raw_value": result}
    except ValueError:
        failures = result["failures"]
        summary = {
            "passed": result["passed"],
            "failure_count": len(failures),
            "failure_sample": [failure[:1024] for failure in failures[:3]],
            "diagnostics_truncated": True,
        }
        check = {"score": result["score"], "raw_value": summary}
    verification["v1_1_score"] = check
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
