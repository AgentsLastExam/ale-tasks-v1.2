#!/usr/bin/env bash
# Calibration case zeros_predictions: All-zero predictions with a matching CSV
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --method zeros
