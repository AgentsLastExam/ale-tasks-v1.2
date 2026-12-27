#!/usr/bin/env bash
# The Python runtime of input/runtime_env/ (uv.lock: numpy 1.26.4, xarray 2025.12.0,
# zarr 2.18.7, torch 2.6.0+cpu, lightning 2.6.1 and the rest, at their locked versions) is
# preinstalled in the system Python 3.12, so there is nothing to install: this checks that it
# imports. Run Python with software/python_with_task_deps.sh, or `python` directly.
set -euo pipefail
exec python3 - <<'PY'
import importlib.metadata as md
import sys

import cftime, dask.array, einops, lightning, numcodecs, numpy, pandas, pyarrow, torch, xarray, zarr  # noqa: E401,F401

names = ("numpy", "pandas", "xarray", "zarr", "cftime", "dask", "pyarrow", "torch", "lightning", "einops")
print(f"Python {sys.version.split()[0]}: " + ", ".join(f"{n} {md.version(n)}" for n in names))
print("runtime ready")
PY
