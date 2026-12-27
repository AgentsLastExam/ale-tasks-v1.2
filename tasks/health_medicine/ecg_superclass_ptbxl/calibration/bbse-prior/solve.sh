#!/usr/bin/env bash
# Runs quick_gbm.py live, offline, as the agent would; it reads no label of a test record.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base=/media/user/data/agenthle/health_medicine/ecg_superclass_ptbxl/ptbxl_1386
work=$(mktemp -d)
cd "$work"
python "$here/quick_gbm.py" superclass "$base" "$base/output/predictions.csv" --features stats --bbse
cd / && rm -rf "$work"
