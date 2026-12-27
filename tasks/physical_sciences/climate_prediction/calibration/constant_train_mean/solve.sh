#!/usr/bin/env bash
# Calibration case constant_train_mean: Constant training-mean map: CSV and the two pr thresholds
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --method constant
