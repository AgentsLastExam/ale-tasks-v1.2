#!/usr/bin/env bash
# Synthetic band test, not an accounting positive. Swap OP values and labels within June,
# size and NYSE status until RMW slope is near 0.79; recompute factors on unchanged returns.
set -euo pipefail
here=$(dirname "$0")
out=/media/user/data/agenthle/business_finance/ff5_public_reconstruction/base/output
python "$here/ff5_reference.py" --out "$out" --work "$HOME/ff5-work"
python "$here/attenuate_rmw.py" "$out" "$HOME/ff5-work" "$here/assets/ff5_2x3_202602.csv" 0.79
