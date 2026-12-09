"""Score the collected output/ tree with the rebuilt v1.1 evaluator (evaluate.py).

The separate verifier gets only the artifact output/; evaluate.py reruns the submitted SUMO
configuration, which may load files from input/, so this verifier first stages its own copy of
the agent's input tree (assets/input) at the same path. A missing output directory scores 0
(v1.1 raised an infrastructure error).
"""

import os
import shutil
from pathlib import Path

from orbit_verify import write

import evaluate

ASSETS = Path("assets")


def stage_input() -> None:
    target = evaluate.BASE / "input"
    if target.exists():
        return
    shutil.copytree(ASSETS / "input", target)
    for root, dirs, files in os.walk(target):
        os.chmod(root, 0o755)
        for f in files:
            os.chmod(os.path.join(root, f), 0o644)


if not evaluate.OUTPUT.is_dir():
    write({"reward": 0.0, "error": f"missing output directory {evaluate.OUTPUT}"})
else:
    stage_input()
    write(evaluate.evaluate(evaluate.OUTPUT, ASSETS))
