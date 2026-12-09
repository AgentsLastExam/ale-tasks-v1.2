#!/usr/bin/env bash
# The reference solution computes the ten poses' metrics from the inputs (a few seconds); it
# copies no answer.
set -euo pipefail
exec python3 "$(dirname "$0")/solve.py"
