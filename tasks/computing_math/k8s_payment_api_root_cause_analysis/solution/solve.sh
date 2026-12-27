#!/usr/bin/env bash
# The reference solution analyses the inputs and writes the report (solve.py); it copies no answer.
set -euo pipefail
exec python3 "$(dirname "$0")/solve.py"
