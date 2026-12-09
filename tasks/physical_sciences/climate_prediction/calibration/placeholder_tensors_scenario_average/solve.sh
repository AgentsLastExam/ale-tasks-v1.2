#!/usr/bin/env bash
# Calibration case placeholder_tensors_scenario_average: uint8 all-zero tensors, metadata.json {} and the 50/50 average of ssp126 and ssp370 member 0 as prediction: the tensor content gate fails
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --method scenario_average --tensors placeholder --metadata empty
