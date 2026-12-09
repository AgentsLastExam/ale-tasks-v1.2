#!/usr/bin/env bash
# Calibration case alt_standardized_tensors: CO2 pattern scaling with the three tensors z-scored by training statistics
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --method co2 --tensors standardized
