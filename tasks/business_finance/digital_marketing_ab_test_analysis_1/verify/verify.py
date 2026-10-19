"""Run the original v1.1 A/B test verifier against this episode's files."""

import contextlib
import io
import json
import sys
from pathlib import Path

import verify_ab_test_outputs

from ale_verify import CheckResult, Verification

TASK_ROOT = Path("/home/user/digital_marketing_ab_test_analysis_1/base")
REFERENCE = Path("assets")


def main() -> None:
    args = [
        "verify_ab_test_outputs.py",
        "--input-dir",
        str(TASK_ROOT / "input"),
        "--reference-dir",
        str(REFERENCE),
        "--output-dir",
        str(TASK_ROOT / "output"),
    ]
    stdout = io.StringIO()
    previous_args = sys.argv
    try:
        sys.argv = args
        with contextlib.redirect_stdout(stdout):
            exit_code = verify_ab_test_outputs.main()
        payload = json.loads(stdout.getvalue())
        score = float(payload.get("score", 0.0)) if exit_code == 0 else 0.0
    except Exception:
        # The original task returns zero if the verifier fails or emits invalid JSON.
        score = 0.0
        payload = {}
    finally:
        sys.argv = previous_args
    verification = Verification()
    verification.check("v1_1_score", CheckResult(score))
    for name, value in payload.get("component_scores", {}).items():
        verification.stat(name, float(value))
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
