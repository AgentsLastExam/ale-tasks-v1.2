#!/usr/bin/env bash
# The task's Python environment is already installed: python and python3 are Python 3.12 with
# every package of input/runtime_env/uv.lock at its locked version (NetworkX 3.6.1 among them),
# and there is no network to install anything else. There is nothing to set up; this reports
# the installed environment.
set -euo pipefail
exec python - <<'PY'
import importlib.metadata as metadata
import sys

print(f"Python {sys.version.split()[0]} at {sys.executable}: the task environment is preinstalled")
for name in ("networkx", "numpy", "pandas", "matplotlib", "geopandas", "shapely", "pyproj", "pyogrio"):
    print(f"  {name} {metadata.version(name)}")
PY
