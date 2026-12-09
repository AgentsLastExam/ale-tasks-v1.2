#!/usr/bin/env bash
# Reference solution: detect the red colonies live with the agent's Python and scikit-image
# (detect_red_colonies.py), writing answer.json and measurements/RedColonies.csv, and keep the
# script under output/workflow/ as the instruction allows.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base=/media/user/data/agenthle/life_sciences/yeast_colony_detection/base
python "$here/detect_red_colonies.py" "$base/input/6-1.jpg" "$base/input/PlateTemplate.png" "$base/output"
mkdir -p "$base/output/workflow"
cp "$here/detect_red_colonies.py" "$base/output/workflow/"
