#!/usr/bin/env bash
# The reference solution trains live, offline, on input/training/ only (honest_pipeline.py: LightGBM
# on hand-crafted features and a small 1D CNN, thresholds chosen on held-out training patients) and
# writes the ensemble's predictions; it reads no label of a test record.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base=/media/user/data/agenthle/health_medicine/ecg_superclass_ptbxl/ptbxl_1386
work=$(mktemp -d)
cd "$work"
python "$here/honest_pipeline.py" superclass "$base" "$base/output/predictions.csv"
cd / && rm -rf "$work"
