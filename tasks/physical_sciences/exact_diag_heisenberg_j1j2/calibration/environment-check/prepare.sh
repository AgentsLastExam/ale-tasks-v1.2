#!/usr/bin/env bash
set -euo pipefail
# Runs as the agent after solve.sh has put an honest output in place; any failed check deletes it,
# so this case earns 1 only when the image is as the instruction says: one Python 3.12 with NumPy
# 2.5.4 and SciPy 1.18.1 and no quantum framework, 4 threads, no network, the rebuilt spec with
# uniform times, and no reference or scorer material anywhere the agent can read (outside the
# calibration cases themselves).
here=$(cd "$(dirname "$0")" && pwd)
base=/media/user/data/agenthle/physical_sciences/exact_diag_heisenberg_j1j2/base
fail() { echo "environment check failed: $*" >&2; rm -f "$base"/output/*; exit 0; }
[ "$(id -un)" = user ] || fail "not running as the agent user"
for p in python python3; do
  [ "$(readlink -f "$(command -v $p)")" = "$(readlink -f /opt/python/bin/python3)" ] || fail "$p is not /opt/python"
done
for p in pip f2py /usr/bin/time; do command -v "$p" >/dev/null || fail "$p not on PATH"; done
[ "${OMP_NUM_THREADS:-}" = 4 ] && [ "${OPENBLAS_NUM_THREADS:-}" = 4 ] && [ "${MKL_NUM_THREADS:-}" = 4 ] || fail "thread variables"
(cd /tmp && python3 - "$base" <<'PY') || fail "python packages or task files"
import importlib.util, os, sys
import numpy, scipy, scipy.sparse.linalg
assert sys.version_info[:2] == (3, 12), sys.version
assert numpy.__version__ == "2.5.4" and scipy.__version__ == "1.18.1", (numpy.__version__, scipy.__version__)
for m in ("quspin", "qutip", "netket", "tenpy", "pyalps", "qiskit", "pyscf"):
    assert importlib.util.find_spec(m) is None, m
base = sys.argv[1]
spec = os.path.join(base, "input", "problem_spec.md")
text = open(spec, encoding="utf-8").read()
for phrase in ("Order the basis by increasing integer value", "on H - E_0", "5 hours"):
    assert phrase in text, phrase
assert "software/python" not in text and "a few Lanczos steps)" not in text
assert sorted(os.listdir(base)) == ["input", "output"], os.listdir(base)
times = {os.lstat(p).st_mtime for p in (base, os.path.join(base, "input"), spec, os.path.dirname(base))}
assert times == {1793059200.0}, times
PY
if python3 -c 'import socket; socket.create_connection(("pypi.org", 443), timeout=5)' 2>/dev/null; then fail "the network is reachable"; fi
hits=$(find / -xdev \( -path /proc -o -path /sys -o -path /dev -o -path /run -o -path "$(dirname "$here")" \) -prune -o \
  \( -name 'reference*.7z' -o -name reference_outputs -o -name reference_extracted -o -name verification_targets.json \
     -o -name score_outputs.py -o -name verify_outputs.py -o -name ed_solver.py \) -print 2>/dev/null | head -5 || true)
[ -z "$hits" ] || fail "reference or scorer material readable: $hits"
