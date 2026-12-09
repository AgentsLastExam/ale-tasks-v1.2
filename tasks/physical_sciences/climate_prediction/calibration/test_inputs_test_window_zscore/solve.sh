#!/usr/bin/env bash
# Calibration case test_inputs_test_window_zscore: Scenario interpolation; tensors z-scored per channel, test_inputs with the test window's own statistics
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --tensors test_window_stats
