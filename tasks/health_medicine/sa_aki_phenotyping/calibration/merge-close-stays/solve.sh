#!/usr/bin/env bash
# Calibration case: close stays merged, derived live from the staged tables (grid.py --one).
set -euo pipefail
base=/media/user/data/agenthle/health_medicine/sa_aki_phenotyping/base
exec python3 "$(dirname "$0")/grid.py" "$base/input/mimic_synthetic" --one "" --variant merge_close_stays --write-csv "$base/output/sa_aki_patients.csv"
