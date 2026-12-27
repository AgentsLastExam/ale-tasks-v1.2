#!/usr/bin/env bash
# Calibration case (positive): a deliberately naive detector run live with the agent's Python
# (naive_threshold.py): R - G smoothed with sigma 1 px, threshold 20, connected components of at
# least 15 px, centroid inside the mask; no colour model, no splitting of touching colonies.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base=/media/user/data/agenthle/life_sciences/yeast_colony_detection/base
python "$here/naive_threshold.py" "$base/input/6-1.jpg" "$base/input/PlateTemplate.png" "$base/output" 20
