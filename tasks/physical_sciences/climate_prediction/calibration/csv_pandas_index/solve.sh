#!/usr/bin/env bash
# Calibration case csv_pandas_index: CO2 pattern scaling; CSV with pandas' unnamed index column before ID and Prediction
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --method co2 --csv pandas_index
