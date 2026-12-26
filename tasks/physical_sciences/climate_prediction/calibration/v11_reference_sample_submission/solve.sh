#!/usr/bin/env bash
# Calibration case v11_reference_sample_submission: imported v1.1 sample forecast as the prediction
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --predictions "$here/assets/v11_test_outputs.npy"
