#!/usr/bin/env bash
# Calibration case one_nan_in_honest_prediction: CO2 pattern scaling with one NaN cell (v1.1's min(1.0, nan) paid it the skill share)
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --method co2 --nan-cell
