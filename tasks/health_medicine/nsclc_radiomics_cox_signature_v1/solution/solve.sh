#!/usr/bin/env bash
# Solve the task the way an agent would, live from the inputs: the four Aerts features of every
# training and held-out patient by PyRadiomics (features.csv), a Cox model on them fit on the
# training labels, risk scores for prediction_ids.csv (solve.py; 15 minutes on 4 CPUs of a busy
# host).
set -euo pipefail
base=/media/user/data/agenthle/health_medicine/nsclc_radiomics_cox_signature_v1/base
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" "$base"
