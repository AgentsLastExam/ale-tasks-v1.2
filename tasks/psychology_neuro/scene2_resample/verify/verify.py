"""Apply the original v1.1 NIfTI, image, and ROI statistics scorer."""

import json
import os
import subprocess
from pathlib import Path

from ale_verify import CheckResult, Verification

ROOT = Path("/home/user/scene2_resample/base")


def main() -> None:
    command = [
        "/usr/bin/python3.10", "verify_outputs.py", "--task-name", "scene2_resample",
        "--input-dir", str(ROOT / "input"), "--reference-dir", "assets",
        "--output-dir", str(ROOT / "output"),
    ]
    env = dict(os.environ, PYTHONPATH=str(Path("assets/python_pkgs").resolve()))
    result = subprocess.run(command, capture_output=True, text=True, check=False, timeout=280, env=env)
    try:
        score = float(json.loads(result.stdout)["score"])
    except (ValueError, KeyError, TypeError):
        score = 0.0
    verification = Verification()
    verification.check("v1_1_score", CheckResult(score))
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
