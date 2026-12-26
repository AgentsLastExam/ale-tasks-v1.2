#!/usr/bin/env bash
# Calibration case: suspected infection from a culture alone, derived live from the staged tables (grid.py --one).
set -euo pipefail
base=/media/user/data/agenthle/health_medicine/sa_aki_phenotyping/base
grid="$(dirname "$0")/grid.py"
csv="$base/output/sa_aki_patients.csv"
python3 "$grid" "$base/input/mimic_synthetic" --one "iv=True" --variant drug_only --write-csv "$csv"
grep -qx 20000011 "$csv"
python3 "$grid" "$base/input/mimic_synthetic" --one "" --variant culture_only --write-csv "$csv"
grep -qx 20000100 "$csv"
