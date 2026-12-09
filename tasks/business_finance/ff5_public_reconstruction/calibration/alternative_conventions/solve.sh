#!/usr/bin/env bash
# Calibration case: a different honest reconstruction, done live (ff5_reference.py is a copy of
# the reference solution's): BE without subtracting preferred stock, foreign-incorporated
# companies kept, the month's average DGS1MO for the risk-free rate; then every file rewritten
# with other valid formatting (reformat.py): rows shuffled, CRLF line ends, a byte-order mark,
# six decimals, assignment columns reordered with an extra column.
set -euo pipefail
here=$(dirname "$0")
out=/media/user/data/agenthle/business_finance/ff5_public_reconstruction/base/output
python "$here/ff5_reference.py" --out "$out" --work "$HOME/ff5-work" --variant alternative
python "$here/reformat.py" "$out"
