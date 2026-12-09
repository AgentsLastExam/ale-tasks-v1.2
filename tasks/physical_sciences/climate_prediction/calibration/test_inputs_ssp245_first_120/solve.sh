#!/usr/bin/env bash
# Calibration case test_inputs_ssp245_first_120: Scenario interpolation; test_inputs from ssp245's first 120 months, not its last
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --tensors test_first_120
