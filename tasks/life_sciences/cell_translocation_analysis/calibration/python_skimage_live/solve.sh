#!/usr/bin/env bash
# Calibration case: a live scikit-image analysis in the agent's Python (segment.py), intensities in
# raw 16-bit counts and 10 px cells.
set -euo pipefail
BASE=/media/user/data/agenthle/life_sciences/cell_translocation_analysis/base
python "$(dirname "$0")/segment.py" "$BASE/input/images" "$BASE/output" 10
