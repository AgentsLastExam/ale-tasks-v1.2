#!/usr/bin/env bash
# Calibration case test_inputs_ssp370: Scenario interpolation; test_inputs from ssp370's months 901-1020, not ssp245's
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --tensors test_ssp370
