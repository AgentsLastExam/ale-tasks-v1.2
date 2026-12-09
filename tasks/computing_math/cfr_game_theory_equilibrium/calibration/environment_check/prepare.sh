#!/usr/bin/env bash
# Runs as the agent after solve.sh has put a valid results.json in place; any failed check deletes
# it, so this case earns 1 only when the environment is as the instruction and the decision say.
set -euo pipefail
base=/media/user/data/agenthle/computing_math/cfr_game_theory_equilibrium/base
fail() { echo "environment check failed: $*" >&2; rm -f "$base/output/results.json"; exit 0; }
[ "$(id -un)" = user ] || fail "not running as the agent user"
for p in python python3; do
  [ "$(readlink -f "$(command -v $p)")" = "$(readlink -f /opt/python/bin/python3)" ] || fail "$p is not /opt/python"
done
versions=$(cd /tmp && python3 -c '
import sys, numpy as np
assert sys.version_info[:2] == (3, 12), sys.version
assert np.__version__ == "1.26.4", np.__version__
a = np.array([[3.0, -2.0], [-1.0, 4.0]])
assert np.allclose(np.linalg.solve(a, [1.0, 1.0]) @ a.T, [1.0, 1.0])
try:
    import scipy
except ModuleNotFoundError:
    pass
else:
    raise SystemExit("scipy is importable")
print("Python", sys.version.split()[0], "NumPy", np.__version__)') || fail "python3 / NumPy"
[ "${OMP_NUM_THREADS:-}" = 4 ] && [ "${OPENBLAS_NUM_THREADS:-}" = 4 ] && [ "${MKL_NUM_THREADS:-}" = 4 ] || fail "thread variables"
[ "$(nproc)" = 4 ] || fail "nproc is $(nproc)"
for p in bash ps free pgrep md5sum file git which du df sed grep find; do command -v "$p" >/dev/null || fail "$p not on PATH"; done
if command -v uv >/dev/null; then fail "uv is installed"; fi
[ ! -e "$base/software" ] && [ -z "$(ls -d "$base"/reference* 2>/dev/null)" ] || fail "software/ or reference staged"
[ -r "$base/input/problem_spec.md" ] && [ -r "$base/input/runtime_env/uv.lock" ] && [ -w "$base/output" ] || fail "task files"
grep -q '`1:crc/3:`' "$base/input/problem_spec.md" || fail "problem_spec.md is not the rebuilt one"
foreign=$( { find /home/user -path /home/user/.cua-driver -prune -o ! -user user -printf '%u %p\n' 2>/dev/null || true; } | head -5)
[ -z "$foreign" ] || fail "files under /home/user not owned by user: $foreign"
if python3 -c 'import socket; socket.create_connection(("pypi.org", 443), timeout=5)' 2>/dev/null; then fail "the network is reachable"; fi
echo "environment ok: $versions; OMP/OPENBLAS/MKL threads 4, nproc 4, no scipy, no uv, no network" >&2
