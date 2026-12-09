#!/usr/bin/env bash
# Calibration case: the Biopython route (solve.py), run live as the agent; it copies no answer.
set -euo pipefail
exec python3 "$(dirname "$0")/solve.py"
