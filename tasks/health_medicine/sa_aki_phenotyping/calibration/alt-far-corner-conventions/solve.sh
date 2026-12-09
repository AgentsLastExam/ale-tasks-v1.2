#!/usr/bin/env bash
# Calibration case: the opposite choice on every open convention, derived live from the staged tables (grid.py --one).
set -euo pipefail
base=/media/user/data/agenthle/health_medicine/sa_aki_phenotyping/base
exec python3 "$(dirname "$0")/grid.py" "$base/input/mimic_synthetic" --one "abx=rx+icu,iv=True,screen=exclude,pick=latest,cultures=blood,abx_time=emar,in_stay=si,onset=max,labs=lab+chart,vaso=any,baseline=delta,episode=any,uo=mimic_daily,aki_rule=any,cr_rule=firstbase" --write-csv "$base/output/sa_aki_patients.csv"
