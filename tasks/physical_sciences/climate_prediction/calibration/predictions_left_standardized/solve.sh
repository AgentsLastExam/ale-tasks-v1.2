#!/usr/bin/env bash
# Calibration case predictions_left_standardized: CO2 pattern scaling saved in z-scored units, not K and mm/day
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --method co2 --standardized-predictions
