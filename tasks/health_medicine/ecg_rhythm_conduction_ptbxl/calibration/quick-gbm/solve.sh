#!/usr/bin/env bash
# Runs quick_gbm.py live, offline, as the agent would; it reads no label of a test record.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base=/media/user/data/agenthle/health_medicine/ecg_rhythm_conduction_ptbxl/ptbxl_2263
work=$(mktemp -d)
cd "$work"
python "$here/quick_gbm.py" rhythm "$base" "$base/output/predictions.csv" --features rhythm
cd / && rm -rf "$work"
