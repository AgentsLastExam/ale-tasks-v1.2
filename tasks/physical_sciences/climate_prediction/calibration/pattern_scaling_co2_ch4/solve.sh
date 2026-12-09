#!/usr/bin/env bash
# Calibration case pattern_scaling_co2_ch4: Pattern scaling on CO2 and CH4; tas mean map 0.411 K
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --method co2_ch4
