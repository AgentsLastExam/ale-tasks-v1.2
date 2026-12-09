#!/usr/bin/env bash
# Calibration case random_tensors: Scenario interpolation with standard-normal random tensors
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --tensors random
