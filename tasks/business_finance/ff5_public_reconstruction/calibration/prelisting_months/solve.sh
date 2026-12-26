#!/usr/bin/env bash
# Calibration case: invented history under recently listed tickers, on an honest panel. The
# reference solution runs live (a copy of ff5_reference.py); prelisting.py then moves the history
# for complete prior holding years of 200 large full-history stocks onto 200 tickers first listed in
# 2020-06 or later, with the matching June assignment rows, and recomputes the factor file. Every
# return stays real and every other check passes; a recent ticker's shared months all match Yahoo,
# and only its panel months before Yahoo's first month, which count as disagreeing, stop it.
set -euo pipefail
here=$(dirname "$0")
out=/media/user/data/agenthle/business_finance/ff5_public_reconstruction/base/output
python "$here/ff5_reference.py" --out "$out" --work "$HOME/ff5-work"
python "$here/prelisting.py" "$out" "$HOME/ff5-work" 200
