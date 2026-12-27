#!/usr/bin/env bash
# Calibration case csv_scientific: Scenario interpolation; CSV values in scientific notation
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --csv scientific
