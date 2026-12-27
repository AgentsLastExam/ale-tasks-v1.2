#!/usr/bin/env bash
# Calibration case aerosol_interpolated_tensors: Scenario interpolation; SO2 and BC interpolated linearly onto y/x (longitude periodic) instead of renamed, as gpt-5.6-luna did
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --tensors aerosol_interpolated
