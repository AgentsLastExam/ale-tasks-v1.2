"""Run the original v1.1 launcher and protected MARC evaluator."""

import json
import subprocess
from pathlib import Path
from ale_verify import write

SUBMISSION = Path("/home/user/marc_remediation_folio_overlay/base/output/submission")
EVALUATOR = Path("assets/evaluator")


def main():
    if not SUBMISSION.exists():
        score, payload = (0.0, {"error": "missing candidate submission"})
    else:
        if not (EVALUATOR / "evaluate.py").exists():
            raise RuntimeError("v1.1 evaluator is missing")
        result = subprocess.run(
            [
                "/usr/bin/python3.12",
                "evaluate_submission.py",
                "--candidate-dir",
                str(SUBMISSION),
                "--evaluator-dir",
                str(EVALUATOR),
            ],
            capture_output=True,
            text=True,
            timeout=120,
        )
        try:
            payload = json.loads(result.stdout) if result.returncode == 0 else {}
            score = float(payload.get("normalized_score", 0.0))
        except (ValueError, TypeError):
            payload, score = ({}, 0.0)
    verification = {}
    verification["v1_1_score"] = {"score": score, "raw_value": payload}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
