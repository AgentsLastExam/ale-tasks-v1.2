#!/usr/bin/env bash
# The reference solution computes the segment from the inputs with pandas; it copies no answer.
set -euo pipefail
exec python3 "$(dirname "$0")/solve.py"
