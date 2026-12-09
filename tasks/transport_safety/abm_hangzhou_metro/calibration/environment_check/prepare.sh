#!/usr/bin/env bash
# Runs as the agent after solve.sh has put valid seed-42 bundles in output/ and output/congested/;
# any failed check deletes output/passenger_records.csv, so this case earns 1 only when the
# environment is as the instruction and the decision say.
set -euo pipefail
base=/media/user/data/agenthle/transport_safety/abm_hangzhou_metro/base
fail() { echo "environment check failed: $*" >&2; rm -f "$base/output/passenger_records.csv"; exit 0; }
[ "$(id -un)" = user ] || fail "not running as the agent user"
for p in python python3; do
  [ "$(readlink -f "$(command -v $p)")" = "$(readlink -f /opt/python/bin/python3)" ] || fail "$p is not /opt/python"
done
cd /tmp
versions=$(python3 -c '
import importlib.metadata as m, sys
lock = {"networkx": "3.6.1", "numpy": "2.4.4", "pandas": "3.0.2", "matplotlib": "3.10.8",
        "geopandas": "1.1.3", "shapely": "2.1.2", "pyproj": "3.7.2", "pyogrio": "0.12.1", "pillow": "12.2.0"}
got = {k: m.version(k) for k in lock}
assert sys.version_info[:2] == (3, 12) and got == lock, got
import networkx, numpy, pandas, matplotlib, geopandas, shapely, pyproj, pyogrio, PIL
print("Python", sys.version.split()[0], "networkx", networkx.__version__, "numpy", numpy.__version__, "pandas", pandas.__version__)') \
  || fail "python3 / locked packages"
bootstrap=$(bash "$base/software/bootstrap_uv_env.sh") || fail "bootstrap_uv_env.sh exited nonzero"
grep -q "networkx 3.6.1" <<<"$bootstrap" || fail "bootstrap_uv_env.sh: $bootstrap"
[ "$(bash "$base/software/python_with_task_deps.sh" -c 'import networkx; print(networkx.__version__)')" = 3.6.1 ] \
  || fail "python_with_task_deps.sh"
[ "${OMP_NUM_THREADS:-}" = 4 ] && [ "${OPENBLAS_NUM_THREADS:-}" = 4 ] && [ "${MKL_NUM_THREADS:-}" = 4 ] || fail "thread variables"
[ "$(nproc)" = 4 ] || fail "nproc is $(nproc)"
for p in bash ps free pgrep pkill md5sum sha256sum cmp file which du df sed awk grep find sort uniq cut head tail tee xxd pip f2py; do
  command -v "$p" >/dev/null || fail "$p not on PATH"
done
[ -x /usr/bin/time ] || fail "GNU time is not installed"
if command -v uv >/dev/null; then fail "uv is installed"; fi
[ -z "$(ls -d "$base"/reference* 2>/dev/null)" ] || fail "reference staged"
leak=$( { find / -xdev \( -path /proc -o -path /sys \) -prune -o \( -name public_model.py -o -name score_outputs.py \) -print 2>/dev/null || true; } | head -3)
[ -z "$leak" ] || fail "the verifier's model is in the image: $leak"
for f in data/afc_hangzhou.csv gis/hangzhou_lines.json gis/hangzhou_stations.json network_config/station_sequence.csv \
         network_config/operation_parameters.json network_config/operation_parameters_congested.json \
         simulation_contract.md output_contract.json task_prompt.md \
         runtime_env/pyproject.toml runtime_env/uv.lock; do
  [ -r "$base/input/$f" ] || fail "input/$f not readable"
done
[ -w "$base/output" ] || fail "output/ not writable"
grep -q "at least two decimal places" "$base/input/output_contract.json" || fail "output_contract.json is not the rebuilt one"
grep -q "The last admission bucket is the operation-end minute itself" "$base/input/simulation_contract.md" \
  || fail "simulation_contract.md is not the rebuilt one"
mtimes=$(find "$base/input" "$base/software" -printf '%T@\n' | sort -u)
[ "$mtimes" = 1793059200.0000000000 ] || fail "input/ and software/ do not share one modification time: $mtimes"
foreign=$( { find /home/user -path /home/user/.cua-driver -prune -o ! -user user -printf '%u %p\n' 2>/dev/null || true; } | head -5)
[ -z "$foreign" ] || fail "files under /home/user not owned by user: $foreign"
if python3 -c 'import socket; socket.create_connection(("pypi.org", 443), timeout=5)' 2>/dev/null; then fail "the network is reachable"; fi
echo "environment ok: $versions; wrappers ok; threads 4, nproc 4, GNU time, no uv, no verifier code, one input mtime, no network" >&2
