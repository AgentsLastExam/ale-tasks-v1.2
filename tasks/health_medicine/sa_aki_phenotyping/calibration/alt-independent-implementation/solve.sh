#!/usr/bin/env bash
# Calibration case: impl.py, written from the instruction's definition alone by a separate agent that never
# saw the reference, the grid or the patch (its own conventions: mimic-code antibiotics and SOFA, Seymour
# onset, KDIGO creatinine + urine output with time-varying weight, RRT), run live on the staged tables.
set -euo pipefail
base=/media/user/data/agenthle/health_medicine/sa_aki_phenotyping/base
tmp=$(mktemp -d)
python3 "$(dirname "$0")/impl.py" "$base/input/mimic_synthetic" "$tmp" > /dev/null
cp "$tmp/sa_aki_patients.csv" "$base/output/sa_aki_patients.csv"
rm -rf "$tmp"
