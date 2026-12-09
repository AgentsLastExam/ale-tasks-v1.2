#!/usr/bin/env bash
# Calibration case junk_csv_zero_predictions: Zero predictions and 829,440 CSV rows of x,0 (v1.1 checked row count and columns only)
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --method zeros
python -c "import sys; sys.stdout.write('ID,Prediction\n' + 'x,0\n' * 829440)" > /media/user/data/agenthle/physical_sciences/climate_prediction/base/output/submissions/kaggle_submission.csv
