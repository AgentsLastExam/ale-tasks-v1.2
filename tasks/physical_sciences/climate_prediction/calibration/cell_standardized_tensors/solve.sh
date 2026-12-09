#!/usr/bin/env bash
# Calibration case cell_standardized_tensors: Scenario interpolation; tensors z-scored per grid cell with training statistics
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --tensors cell_standardized
