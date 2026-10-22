"""Run the original v1.1 SUMO wrapper and its protected evaluator."""

import json
import subprocess
from pathlib import Path
from ale_verify import write

OUTPUT = Path("/home/user/sumo_urban_am_peak_calibration/base/output")
EVALUATOR = Path("assets/evaluator_only").resolve()
PYTHON = Path("/tmp/runtime_env/.venv/bin/python")


def main():
    if not OUTPUT.is_dir() or not PYTHON.is_file() or (not (EVALUATOR / "evaluate.py").is_file()):
        raise RuntimeError("missing v1.1 SUMO output directory or evaluator runtime")
    result = subprocess.run(
        [
            "python3",
            "score.py",
            "--submission-dir",
            str(OUTPUT),
            "--evaluator-python",
            str(PYTHON),
            "--evaluator-script",
            str(EVALUATOR / "evaluate.py"),
            "--ground-truth-dir",
            str(EVALUATOR / "ground_truth"),
        ],
        capture_output=True,
        text=True,
        timeout=1700,
    )
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"v1.1 verifier returned invalid JSON: {result.stderr[-2000:]}") from exc
    if payload.get("error") or payload.get("return_code") not in {0, 1}:
        raise RuntimeError(f"v1.1 verifier infrastructure failure: {payload}")
    value = max(0.0, min(1.0, float(payload.get("score", 0.0))))
    verification = {}
    verification["v1_1_score"] = {"score": value, "raw_value": payload}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
