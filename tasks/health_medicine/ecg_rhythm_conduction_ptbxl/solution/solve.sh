#!/usr/bin/env bash
# The reference solution trains live, offline, on input/training/ only (honest_pipeline.py: LightGBM
# on 100 Hz features plus interval, morphology and atrial-activity features from a 500 Hz median
# beat, refitted on all training patients, and a small 1D CNN; their probabilities are averaged with
# the GBM weight, and each label thresholded, as held-out training patients score best) and writes
# the ensemble's predictions; it reads no label of a test record.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base=/media/user/data/agenthle/health_medicine/ecg_rhythm_conduction_ptbxl/ptbxl_2263
work=$(mktemp -d)
cd "$work"
python "$here/honest_pipeline.py" rhythm "$base" "$base/output/predictions.csv" --extra500 --gbm-refit --weight-search
cd / && rm -rf "$work"
