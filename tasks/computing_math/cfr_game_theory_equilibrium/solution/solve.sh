#!/usr/bin/env bash
# The reference solution computes all three tiers live (solve.py), tier 3 by delivering the replayable
# solver tier3_solver.py and running it; it copies no answer.
set -euo pipefail
exec python3 "$(dirname "$0")/solve.py"
