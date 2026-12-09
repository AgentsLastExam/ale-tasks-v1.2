"""Build check, run as the agent: Python, NumPy, SciPy, threads, the task directory, a small ED."""
import importlib.util
import os
import shutil
import sys

import numpy as np
import scipy
import scipy.sparse as sp
import scipy.sparse.linalg as sla
from scipy.linalg import eigh_tridiagonal

base = sys.argv[1]
task = os.path.dirname(base)
assert sys.version_info[:2] == (3, 12), sys.version
assert np.__version__ == "2.5.4", np.__version__
assert scipy.__version__ == "1.18.1", scipy.__version__
assert os.path.realpath(shutil.which("python")).startswith("/opt/python/"), shutil.which("python")
assert os.path.realpath(shutil.which("python3")).startswith("/opt/python/"), shutil.which("python3")
for name in ("quspin", "qutip", "netket", "tenpy", "pyalps", "qiskit", "pyscf", "openfermion"):
    assert importlib.util.find_spec(name) is None, f"{name} must not be installed"
for var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    assert os.environ.get(var) == "4", (var, os.environ.get(var))
spec = os.path.join(base, "input", "problem_spec.md")
text = open(spec, encoding="utf-8").read()
assert "Order the basis by increasing integer value" in text and "software/python" not in text
assert sorted(os.listdir(base)) == ["input", "output"], os.listdir(base)
assert os.listdir(os.path.join(base, "output")) == []
assert os.access(os.path.join(base, "output"), os.W_OK)
times = set()
for root, dirs, files in os.walk(task):
    for name in [root] + [os.path.join(root, f) for f in files]:
        times.add(os.lstat(name).st_mtime)
assert len(times) == 1, f"task directory entries have {len(times)} different mtimes"

# 10-site periodic Heisenberg chain, S_z = 0: eigsh against dense eigh, and a Lanczos tridiagonal
n = 10
states = np.array([s for s in range(1 << n) if bin(s).count("1") == n // 2])
index = {int(s): k for k, s in enumerate(states)}
rows, cols, vals, diag = [], [], [], np.zeros(len(states))
for k, s in enumerate(states):
    for i in range(n):
        j = (i + 1) % n
        if ((s >> i) & 1) == ((s >> j) & 1):
            diag[k] += 0.25
        else:
            diag[k] -= 0.25
            rows.append(index[int(s) ^ ((1 << i) | (1 << j))]); cols.append(k); vals.append(0.5)
H = (sp.csr_matrix((vals, (rows, cols)), shape=(len(states),) * 2) + sp.diags(diag)).tocsr()
e_sparse = sla.eigsh(H, k=1, which="SA")[0][0]
e_dense = np.linalg.eigvalsh(H.toarray())[0]
assert abs(e_sparse - e_dense) < 1e-9 and abs(e_dense + 4.515446354492) < 1e-8, (e_sparse, e_dense)
t = eigh_tridiagonal(np.zeros(5), np.ones(4), eigvals_only=True)
assert abs(t[-1] - 2 * np.cos(np.pi / 6)) < 1e-12
print("python", sys.version.split()[0], "numpy", np.__version__, "scipy", scipy.__version__, "chain E0", round(float(e_dense), 9))
