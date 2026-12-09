#!/usr/bin/env bash
# Solve the task the way an agent would: calibrate the geometry from the nominal one with
# reconstruct.py's LEAP pipeline, live from the inputs (solve.py).
set -euo pipefail
base=/media/user/data/agenthle/health_medicine/ct_geometry_calibration_catphan/instance_1
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" "$base"
