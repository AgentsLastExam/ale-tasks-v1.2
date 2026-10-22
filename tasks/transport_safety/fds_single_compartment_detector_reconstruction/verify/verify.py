"""Run the original safe multi-scenario evaluator."""

import json
import subprocess
import sys
from pathlib import Path
from ale_verify import write

OUTPUT = Path("/home/user/fds_single_compartment_detector_reconstruction/base/output")
REFERENCE = Path("assets/evaluator_reference")


def main():
    if not (OUTPUT / "reconstruct_fire_case.py").exists():
        result = {"score": 0.0, "reason": "missing submission"}
    else:
        proc = subprocess.run(
            [
                sys.executable,
                "evaluate_submission_safe.py",
                "--submission-dir",
                str(OUTPUT),
                "--reference-dir",
                str(REFERENCE),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        try:
            result = json.loads(proc.stdout)
        except (ValueError, TypeError):
            result = {"score": 0.0, "reason": "evaluator returned invalid JSON"}
    try:
        score = max(0.0, min(1.0, float(result.get("score", 0.0)) / 100.0))
    except (ValueError, TypeError):
        score = 0.0
    verification = {}
    verification["v1_1_score"] = {"score": score, "raw_value": result}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
