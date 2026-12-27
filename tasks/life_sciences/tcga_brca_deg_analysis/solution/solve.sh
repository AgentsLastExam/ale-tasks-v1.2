#!/usr/bin/env bash
# The reference solution runs the analysis live from the staged inputs; it copies no answer.
set -euo pipefail
exec python3 "$(dirname "$0")/solve.py"
