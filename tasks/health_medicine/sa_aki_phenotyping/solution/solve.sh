#!/usr/bin/env bash
# Reference solution: grid.py implements the mimic-code Sepsis-3 and KDIGO concepts with a switch for
# every convention the definitions leave open, runs all 147,456 reasonable combinations on the staged
# tables and writes the cohort only when they all agree (it exits 1 otherwise).
set -euo pipefail
base=/media/user/data/agenthle/health_medicine/sa_aki_phenotyping/base
exec python3 "$(dirname "$0")/grid.py" "$base/input/mimic_synthetic" --write-csv "$base/output/sa_aki_patients.csv"
