#!/usr/bin/env bash
# Calibration case csv_float64_values: CO2 pattern scaling; CSV written from float64 values, test_predictions.npy saved as float32
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --method co2 --csv float64_values
