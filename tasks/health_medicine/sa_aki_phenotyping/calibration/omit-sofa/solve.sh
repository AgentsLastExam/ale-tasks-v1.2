#!/usr/bin/env bash
# Calibration case: no SOFA check, derived live from the staged tables (grid.py --one).
set -euo pipefail
base=/media/user/data/agenthle/health_medicine/sa_aki_phenotyping/base
grid="$(dirname "$0")/grid.py"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
for cultures in all blood; do
    python3 "$grid" "$base/input/mimic_synthetic" --one "cultures=$cultures" --variant omit_sofa --write-csv "$tmp/$cultures"
    grep -qx 20000104 "$tmp/$cultures"
done
cmp "$tmp/all" "$tmp/blood"
cp "$tmp/all" "$base/output/sa_aki_patients.csv"
