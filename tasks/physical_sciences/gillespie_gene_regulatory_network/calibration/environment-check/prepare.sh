#!/usr/bin/env bash
set -euo pipefail
# Runs as the agent after solve.sh has put the reference output in place; any failed check deletes
# it, so this case earns the frozen reference score only with the declared image: Python 3.12 with
# NumPy 2.4.4 and nothing banned, no uv, 4 threads, no network, the rebuilt spec, and no reference
# material anywhere the agent can read (outside the calibration cases themselves).
here=$(cd "$(dirname "$0")" && pwd)
base=/media/user/data/agenthle/physical_sciences/gillespie_gene_regulatory_network/base
fail() { echo "environment check failed: $*" >&2; rm -f "$base"/output/*; exit 0; }
[ "$(id -un)" = user ] || fail "not running as the agent user"
for p in python python3; do
  [ "$(readlink -f "$(command -v $p)")" = "$(readlink -f /opt/python/bin/python3)" ] || fail "$p is not /opt/python"
done
for p in pip f2py; do command -v "$p" >/dev/null || fail "$p not on PATH"; done
[ -x /usr/bin/time ] || fail "GNU time missing"
if command -v uv >/dev/null; then fail "uv is installed"; fi
[ "${OMP_NUM_THREADS:-}" = 4 ] && [ "${OPENBLAS_NUM_THREADS:-}" = 4 ] && [ "${MKL_NUM_THREADS:-}" = 4 ] || fail "thread variables"
(cd /tmp && python3 - "$base" <<'PY') || fail "python packages or task files"
import importlib.util, os, sys
import numpy
assert sys.version_info[:2] == (3, 12), sys.version
assert numpy.__version__ == "2.4.4", numpy.__version__
for m in ("scipy", "gillespy2", "stochpy", "biosimulators", "basico", "COPASI", "numba", "pandas", "sklearn"):
    assert importlib.util.find_spec(m) is None, m
spec = open(os.path.join(sys.argv[1], "input", "problem_spec.md"), encoding="utf-8").read()
for phrase in ("tier1_trace.json", "initial_state", "numpy.logspace(0, 4, 50)", "speedup_factor` > 1"):
    assert phrase in spec, phrase
assert not os.path.exists(os.path.join(sys.argv[1], "input", "runtime_env"))
assert sorted(os.listdir(os.path.join(sys.argv[1]))) == ["input", "output"], os.listdir(sys.argv[1])
PY
if python3 -c 'import socket; socket.create_connection(("pypi.org", 443), timeout=5)' 2>/dev/null; then fail "the network is reachable"; fi
hits=$(find / -xdev \( -path /proc -o -path /sys -o -path /dev -o -path /run -o -path "$(dirname "$here")" \) -prune -o \
  \( -name expectations.json -o -name 'reference*.7z' -o -name reference_extracted -o -name score_outputs.py \
     -o -name build_expectations.py \) -print 2>/dev/null | head -5 || true)
[ -z "$hits" ] || fail "reference or scorer material readable: $hits"
