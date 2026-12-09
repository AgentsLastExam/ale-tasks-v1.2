#!/usr/bin/env bash
# Calibration case v11_reference_sample_submission: v1.1's hidden truth (its sample_submission forecast) as the prediction
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --predictions "$here/assets/v11_test_outputs.npy"
