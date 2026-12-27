#!/usr/bin/env bash
# Calibration case csv_x_before_y: CO2 pattern scaling; CSV rows ordered x before y: the CSV's 0.05 is lost
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --method co2 --csv x_before_y
