#!/usr/bin/env bash
# Calibration case missing_csv: CO2 pattern scaling without the CSV, a required file
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --method co2 --csv none
