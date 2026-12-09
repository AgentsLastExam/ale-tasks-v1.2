#!/usr/bin/env bash
# Calibration case pattern_scaling_member_mean_fit: CO2 pattern scaling fitted on the 3-member mean, member-0 tensors saved; tas mean map 0.496 K
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --method co2_member_mean
