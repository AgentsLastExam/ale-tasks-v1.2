#!/usr/bin/env bash
# Calibration case: an independent derivation (alt.py) run live through the wrapper with a leading
# `python3`: statsmodels formula API (patsy) GLM Binomial fits, pandas booleans written True/False.
set -euo pipefail
exec /media/user/data/agenthle/health_medicine/nhanes_confounder_sensitivity_analysis/base/software/python_with_task_deps.sh \
  python3 "$(dirname "$0")/alt.py"
