"""Score the collected output/ with score.py under the environment's own Python 3.10, then, once
every check has passed, have the run's LLM Judge check views and written QA (plot_judge.py).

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
        judged = plot_judge.check(result['judge_files'], result['qa_evidence'], figure_judge)
        record['checks'].update(judged)
        record['failed'] = [key for key, verdict in judged.items() if not verdict['ok']]
        if record['failed']:
            record["reward"] = 0.0
    blocked = []
    for key in record['failed']:
        notes = record['checks'].get(key, {}).get('notes', [])
        if key not in record['checks'] or (notes and all(note.startswith('not computed:') for note in notes)):
            blocked.append(key)
    record['diagnostics'] = {
        'passed': [key for key, verdict in record['checks'].items() if verdict['ok']],
        'failed_on_evidence': [key for key in record['failed'] if key not in blocked],
        'not_evaluated': blocked + ([] if reward else ['figures_judge', 'written_qa_judge']),
    }

write(finite(record))
