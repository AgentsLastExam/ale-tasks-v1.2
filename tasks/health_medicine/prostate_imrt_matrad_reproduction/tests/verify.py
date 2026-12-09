"""Score the collected output/ with score.py under the environment's own Python 3.10, then, once
every check has passed, have the run's LLM Judge look at the three isodose figures (plot_judge.py).

This separate verifier runs on the Task's environment image, so it has the same GNU Octave
6.4.0, matRad c014dc82 and IPOPT mex the agent planned with; score.py (run with -I, so no user
site-packages, no PYTHON* variables and no imports from the working directory) reads the
artifacts and this verifier's own copy of the inputs (assets/) and runs recompute.m in Octave.
A bundle that cannot be scored is a 0 with its reasons; score.py failing to produce a result, or
a failed Judge call, is a verifier error and propagates.
"""
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

from orbit_verify import judge, write

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import plot_judge  # noqa: E402


def finite(value):
    if isinstance(value, dict):
        return {str(k): finite(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [finite(v) for v in value]
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    return value


def figure_judge(prompt, schema, files):
    return judge("llm", "figures", prompt=prompt, output_schema=schema, files=files)


with tempfile.TemporaryDirectory(prefix="prostate-verify-") as work:
    result_path = Path(work) / "result.json"
    env = {"PATH": "/opt/rtplan-matrad/bin:/usr/bin:/bin", "HOME": work, "LANG": "C.UTF-8",
           "OMP_NUM_THREADS": "4", "OPENBLAS_NUM_THREADS": "4", "MKL_NUM_THREADS": "4"}
    proc = subprocess.run(
        ["/opt/rtplan-matrad/bin/python3", "-I", str(HERE / "score.py"), "--assets", str(HERE / "assets"),
         "--work", work, "--result", str(result_path)],
        cwd=work, env=env, capture_output=True, text=True, timeout=3000,
    )
    if proc.returncode != 0 or not result_path.is_file():
        raise RuntimeError(f"score.py exited {proc.returncode}: {proc.stderr[-4000:]}")
    result = json.loads(result_path.read_text())
    reward = min(1.0, max(0.0, float(result["reward"])))
    record = {"reward": reward, "failed": result["failed"], "checks": result["checks"]}
    if reward == 1.0:
        passed, votes = plot_judge.check(result["judge_files"], figure_judge)
        record["checks"]["figures_judge"] = {"ok": all(passed.values()), "passed": passed, "votes": votes}
        if not all(passed.values()):
            record["reward"] = 0.0
            record["failed"] = ["figures_judge"]

write(finite(record))
