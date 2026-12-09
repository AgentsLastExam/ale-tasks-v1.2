#!/usr/bin/env bash
# Calibration case scenario_average_honest: Correct tensors and the 50/50 average of ssp126 and ssp370 member 0 as prediction, no model: accurate, so full credit
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --method scenario_average
