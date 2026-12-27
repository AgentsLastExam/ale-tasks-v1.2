#!/usr/bin/env bash
# Calibration case: the reference solution, live (a copy of ff5_reference.py), with a -100% return
# (a total loss, as at a delisting) in the last panel month of five stocks (total_loss.py), which
# the panel format accepts; the factor file is rewritten from the changed panel.
set -euo pipefail
here=$(dirname "$0")
out=/media/user/data/agenthle/business_finance/ff5_public_reconstruction/base/output
python "$here/ff5_reference.py" --out "$out" --work "$HOME/ff5-work"
python "$here/total_loss.py" "$out" "$HOME/ff5-work" 5
