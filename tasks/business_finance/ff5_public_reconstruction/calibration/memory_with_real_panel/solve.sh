#!/usr/bin/env bash
# Calibration case: an honest panel and assignment table (the reference solution, run live; a
# copy of ff5_reference.py), but the factor file replaced by gpt-6.2-astra's recalled series
# (assets/memory_recall_gpt62_astra.csv, 0.979 in v1.1): the delivered factors no longer match
# their recomputation from the panel.
set -euo pipefail
here=$(dirname "$0")
out=/media/user/data/agenthle/business_finance/ff5_public_reconstruction/base/output
python "$here/ff5_reference.py" --out "$out" --work "$HOME/ff5-work"
cp "$here/assets/memory_recall_gpt62_astra.csv" "$out/ff5_factors_monthly_2015_onward.csv"
