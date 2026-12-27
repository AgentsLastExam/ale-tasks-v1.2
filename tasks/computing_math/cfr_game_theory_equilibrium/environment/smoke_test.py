"""Build-time smoke test, run as the agent: the interpreter and NumPy the instruction names, the
staged inputs, a writable output/, and a short NumPy regret-matching run on tier 1's matrix."""

import os
import shutil
import sys
from pathlib import Path

import numpy as np

base = Path(sys.argv[1])
assert sys.version_info[:2] == (3, 12), sys.version
assert np.__version__ == "1.26.4", np.__version__
python3 = shutil.which("python3")
assert python3 and os.path.realpath(python3).startswith("/opt/python/"), python3
for name in ("problem_spec.md", "runtime_env/pyproject.toml", "runtime_env/uv.lock"):
    assert (base / "input" / name).read_text().strip(), name
spec = (base / "input/problem_spec.md").read_text()
assert "`1:crc/3:`" in spec and "1e-6" in spec, "problem_spec.md is not the rebuilt one"
assert all(name in spec for name in ("tier2_solver.py", "tier3_solver.py", "strategy_sum", "regrets"))
assert os.access(base / "output", os.W_OK) and not any((base / "output").iterdir())

A = np.array([[3, -2, 5, 1, -4], [-1, 4, -3, 2, 6], [7, -5, 0, -1, 3],
              [-6, 8, 2, 4, -2], [1, 3, -7, 5, 0]], dtype=float)
regret_x, regret_y, sum_x, sum_y = (np.zeros(5) for _ in range(4))


def matched(regret):
    positive = np.maximum(regret, 0.0)
    return positive / positive.sum() if positive.sum() > 0 else np.full(5, 0.2)


for _ in range(20000):
    x, y = matched(regret_x), matched(regret_y)
    row_payoffs, col_payoffs = A @ y, x @ A
    regret_x += row_payoffs - x @ row_payoffs
    regret_y += x @ row_payoffs - col_payoffs
    sum_x += x
    sum_y += y
x, y = sum_x / sum_x.sum(), sum_y / sum_y.sum()
low, high = float((x @ A).min()), float((A @ y).max())
assert low <= 1 + 1e-9 and high >= 1 - 1e-9 and high - low < 0.05, (low, high)
print(sys.executable, sys.version.split()[0], "numpy", np.__version__,
      f"regret matching brackets the value 1: [{low:.4f}, {high:.4f}]")
