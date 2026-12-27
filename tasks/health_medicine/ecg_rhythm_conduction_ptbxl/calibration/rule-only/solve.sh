#!/usr/bin/env bash
# Runs rules.py live, offline, as the agent would; it reads no label of a test record.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base=/media/user/data/agenthle/health_medicine/ecg_rhythm_conduction_ptbxl/ptbxl_2263
work=$(mktemp -d)
cd "$work"
python "$here/rules.py" "$base" "$base/output/predictions.csv"
cd / && rm -rf "$work"
