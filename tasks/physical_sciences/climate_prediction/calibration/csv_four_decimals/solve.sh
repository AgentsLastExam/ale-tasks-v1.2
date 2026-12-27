#!/usr/bin/env bash
# Calibration case csv_four_decimals: Scenario interpolation; CSV values to 4 decimals, not the contract's 6: the CSV's 0.05 is lost
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --csv four_decimals
