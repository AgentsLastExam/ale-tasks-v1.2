#!/usr/bin/env bash
# Run Python with the task's runtime, which is preinstalled in the system Python 3.12
# (see bootstrap_runtime.sh): every argument goes to python3 unchanged.
exec python3 "$@"
