#!/usr/bin/env bash
set -euo pipefail
base=/media/user/data/agenthle/health_medicine/sa_aki_phenotyping/base
tmp=$(mktemp -d)
python3 "$(dirname "$0")/impl.py" "$base/input/mimic_synthetic" "$tmp" > /dev/null
python3 "$(dirname "$0")/audit.py" "$base/input/mimic_synthetic/icu/icustays.csv.gz" "$tmp"
cp "$tmp/sa_aki_patients.csv" "$base/output/sa_aki_patients.csv"
rm -rf "$tmp"
