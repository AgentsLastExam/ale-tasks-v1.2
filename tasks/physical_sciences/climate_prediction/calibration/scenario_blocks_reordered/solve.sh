#!/usr/bin/env bash
# Calibration case scenario_blocks_reordered: Scenario interpolation; training rows in scenario blocks ssp585, ssp126, ssp370
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --tensors blocks_reordered
