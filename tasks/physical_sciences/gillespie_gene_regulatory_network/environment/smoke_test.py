"""Build check, run as the agent: the agent's Python and NumPy, nothing banned, a short SSA run."""
import importlib.util
import math
import os
import shutil
import sys

import numpy as np

base = sys.argv[1]
assert sys.version_info[:2] == (3, 12), sys.version
assert np.__version__ == "2.4.4", np.__version__
for name in ("scipy", "gillespy2", "stochpy", "biosimulators", "basico", "COPASI", "pandas", "numba"):
    assert importlib.util.find_spec(name) is None, f"{name} must not be installed"
assert shutil.which("uv") is None, "uv must not be installed"
assert os.environ.get("OMP_NUM_THREADS") == "4", os.environ.get("OMP_NUM_THREADS")
assert os.path.isfile(os.path.join(base, "input", "problem_spec.md"))
assert not os.path.exists(os.path.join(base, "input", "runtime_env"))
times = set()
for root, dirs, files in os.walk(os.path.dirname(base)):
    for name in [root] + [os.path.join(root, f) for f in files]:
        times.add(os.lstat(name).st_mtime)
assert len(times) == 1, f"task directory entries have {len(times)} different mtimes"
# 20,000 events of the birth-death process from X(0) = 0, seed 42: near Poisson(100) after the climb
rng = np.random.default_rng(42)
u = rng.random(40000)
x, xs = 0, []
for i in range(20000):
    a0 = 100.0 + x
    _ = -math.log(1.0 - u[2 * i]) / a0
    x += 1 if u[2 * i + 1] * a0 < 100.0 else -1
    xs.append(x)
m = float(np.mean(xs[5000:]))
assert 95 < m < 105, m
print("python", sys.version.split()[0], "numpy", np.__version__, "birth-death mean", round(m, 2))
