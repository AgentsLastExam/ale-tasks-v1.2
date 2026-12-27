#!/usr/bin/env bash
# Runs the task's Python: python and python3 are Python 3.12 with every package of
# input/runtime_env/uv.lock installed at its locked version (NetworkX 3.6.1 among them).
exec python "$@"
