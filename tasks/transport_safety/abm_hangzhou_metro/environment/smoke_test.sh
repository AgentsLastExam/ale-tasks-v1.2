#!/usr/bin/env bash
# Build-time smoke test, run as the agent with a scratch HOME (see the Dockerfile).
set -euo pipefail
base=$1
[ "$(id -un)" = user ]
for p in python python3; do
  [ "$(readlink -f "$(command -v $p)")" = "$(readlink -f /opt/python/bin/python3)" ]
done
for tool in pip f2py fonttools pyproj; do command -v "$tool" >/dev/null; done
if command -v uv >/dev/null; then echo "uv must not be installed" >&2; exit 1; fi
cd "$HOME"
bash "$base/software/bootstrap_uv_env.sh"
bash "$base/software/python_with_task_deps.sh" -c 'import networkx, sys; assert networkx.__version__ == "3.6.1"; print("wrapper:", sys.executable, "networkx", networkx.__version__)'
python3 /tmp/smoke/smoke_test.py "$base"
