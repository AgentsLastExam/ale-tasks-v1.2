#!/usr/bin/env bash
# Runs Python in the task's runtime: the system Python 3.12 (`python3`), where the packages
# pinned in ../input/runtime_env/pyproject.toml are preinstalled.
set -euo pipefail
exec python3 "$@"
