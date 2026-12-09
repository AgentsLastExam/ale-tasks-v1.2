#!/usr/bin/env bash
# Calibration case pattern_scaling_co2: Per cell and calendar month, tas/pr linear in CO2 over the training scenarios; tas mean map 0.478 K
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --method co2
