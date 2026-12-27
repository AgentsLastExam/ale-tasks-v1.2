#!/usr/bin/env bash
# Calibration case tensors_months_outer: Scenario interpolation; training rows by month, then scenario
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --tensors months_outer
