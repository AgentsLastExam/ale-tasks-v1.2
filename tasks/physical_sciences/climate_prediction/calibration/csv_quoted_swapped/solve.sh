#!/usr/bin/env bash
# Calibration case csv_quoted_swapped: Scenario interpolation; CSV fields quoted, Prediction column before ID
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --csv quoted_swapped
