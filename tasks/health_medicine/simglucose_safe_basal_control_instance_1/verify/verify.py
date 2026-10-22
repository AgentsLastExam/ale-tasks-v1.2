"""Execute the original v1.1 hidden simulator and proxy-score calculation."""

import json
import math
import os
import subprocess
import tempfile
from pathlib import Path
from ale_verify import write
from score_hidden_summary import score_hidden_summary

ROOT = Path("/home/user/simglucose_safe_basal_control_instance_1/base")
SUBMISSION = ROOT / "output/submission"
REFERENCE = Path("assets/reference").resolve()


def main():
    score = 0.0
    result = {"reason": "required submission is missing"}
    if all(
        (
            path.exists()
            for path in (SUBMISSION, SUBMISSION / "controller.py", SUBMISSION / "metadata.json")
        )
    ):
        with tempfile.TemporaryDirectory(prefix="simglucose-runtime-check-") as runtime:
            for name in ("pyproject.toml", "uv.lock"):
                subprocess.run(
                    ["cp", str(ROOT / "input/runtime_env" / name), str(Path(runtime) / name)],
                    cwd=ROOT,
                    check=True,
                    timeout=30,
                )
        env = dict(os.environ, PYTHONPATH=f"{ROOT / 'input'}:{REFERENCE}")
        summary_path = Path("/tmp/simglucose-hidden-summary.json")
        subprocess.run(
            [
                "/opt/simglucose-eval/.venv/bin/python",
                str(REFERENCE / "private/evaluate_hidden.py"),
                "--submission-dir",
                str(SUBMISSION),
                "--output",
                str(summary_path),
            ],
            cwd=ROOT,
            env=env,
            check=True,
            timeout=3600,
        )
        summary = json.loads(summary_path.read_text())["summary"]
        episodes = summary.get("episodes")
        catastrophic = summary.get("catastrophic_episode_count")
        mean_tir = summary.get("mean_tir_70_180")
        if (
            type(episodes) is not int
            or episodes <= 0
            or type(catastrophic) is not int
            or (not 0 <= catastrophic <= episodes)
            or (type(mean_tir) not in (int, float))
            or (not math.isfinite(mean_tir))
            or (not 0 <= mean_tir <= 1)
        ):
            raise RuntimeError(f"invalid hidden summary score inputs: {summary!r}")
        result = score_hidden_summary(summary).to_dict()
        score = result["score"]
    verification = {}
    verification["v1_1_score"] = {"score": score, "raw_value": result}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
