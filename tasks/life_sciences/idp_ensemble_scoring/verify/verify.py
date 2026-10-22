"""Apply the release's strict CSV and two-decimal cell scoring contract."""

import json
import math
import subprocess
import sys
from pathlib import Path
from ale_verify import write

OUTPUT = Path("/home/user/idp_ensemble_scoring/default/output/Final_Output.csv")
REFERENCE = Path("assets/Expected_Final_Output.csv")


def main():
    for path in (REFERENCE.parent, REFERENCE):
        if not path.exists():
            raise RuntimeError(f"evaluator-controlled reference missing: {path}")
    result = subprocess.run(
        [
            sys.executable,
            "score_output.py",
            "--output-file",
            str(OUTPUT),
            "--reference-file",
            str(REFERENCE),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if result.returncode:
        raise RuntimeError("IDP evaluator failed: " + result.stderr[:400])
    try:
        payload = json.loads(result.stdout)
        if not isinstance(payload, dict) or "error" in payload:
            raise ValueError("Invalid evaluator result")
        score = float(payload["score"])
        if not math.isfinite(score) or not 0 <= score <= 1:
            raise ValueError("Invalid evaluator score")
    except (ValueError, TypeError, KeyError) as exc:
        raise RuntimeError("Could not parse valid IDP evaluator result") from exc
    verification = {}
    verification["v1_1_score"] = {"score": score, "raw_value": payload}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
