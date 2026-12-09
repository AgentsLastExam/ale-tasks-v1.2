#!/usr/bin/env bash
# Calibration case zero_train_tensors_honest_prediction: CO2 pattern scaling with all-zero float32 tensors: the tensor content gate fails
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --method co2 --tensors zeros
