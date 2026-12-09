#!/usr/bin/env bash
# Calibration case transposed_grid_predictions: CO2 pattern scaling saved as (120, 2, 72, 48): the shape gate fails
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --method co2 --transpose-grid
