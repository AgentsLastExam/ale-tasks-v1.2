#!/usr/bin/env bash
# Runs a command (usually `python your_script.py`) with the machine's Python 3.12, which has the
# packages locked in input/runtime_env/ installed. A script path alone runs with python, as
# v1.1's `uv run` did.
set -euo pipefail
export PATH="/opt/python/bin:$PATH"
case "${1:-}" in
  *.py) exec python "$@" ;;
esac
exec "$@"
