#!/usr/bin/env bash
# Calibration case: an honest reconstruction, done live (ff5_reference.py is a copy of the
# reference solution's), whose total returns come from the split-adjusted close and the dividends
# paid in the month, (close + dividends) / last month's close - 1, instead of Yahoo's adjusted
# close: the return check's 0.002 tolerance must accept this valid way of computing total returns.
set -euo pipefail
exec python "$(dirname "$0")/ff5_reference.py" \
  --out /media/user/data/agenthle/business_finance/ff5_public_reconstruction/base/output \
  --work "$HOME/ff5-work" --variant dividends
