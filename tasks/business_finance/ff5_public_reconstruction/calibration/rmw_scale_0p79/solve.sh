#!/usr/bin/env bash
# Calibration case: an RMW slope just below v1.1's 0.8-1.25 band on a real reconstruction. The
# reference solution runs live (a copy of ff5_reference.py); attenuate_rmw.py then measures OP
# with error the way public data does, without touching the returns (they must match Yahoo Finance
# month by month): robust and weak stocks of the same June and size group swap their op values and
# op_group labels, pair by pair, until the recomputed RMW, regressed on the published one, has
# slope 0.79; the factor file is rewritten from the changed table.
set -euo pipefail
here=$(dirname "$0")
out=/media/user/data/agenthle/business_finance/ff5_public_reconstruction/base/output
python "$here/ff5_reference.py" --out "$out" --work "$HOME/ff5-work"
python "$here/attenuate_rmw.py" "$out" "$HOME/ff5-work" "$here/assets/ff5_2x3_202602.csv" 0.79
