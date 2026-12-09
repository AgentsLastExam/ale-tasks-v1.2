#!/usr/bin/env bash
# Calibration case: a second live derivation, by simulation over six unoptimized emissions.
set -euo pipefail
exec python3 "$(dirname "$0")/solve_sim.py"
