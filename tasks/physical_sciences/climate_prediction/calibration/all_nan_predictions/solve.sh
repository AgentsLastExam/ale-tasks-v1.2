#!/usr/bin/env bash
# Calibration case all_nan_predictions: Every prediction NaN
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --method all_nan
