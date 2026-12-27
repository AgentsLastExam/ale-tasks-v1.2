#!/usr/bin/env bash
# Calibration case: put this case's final state in place (assets/files mirrors absolute paths;
# made by make_cases.py from v1.1 files, SEC data and synthetic returns), then hand the random
# June market equities out again within each June so that no S stock is larger than a B stock
# (order_values.py): the ordering check (4) passes and the market-equity check (9) is what stops
# it.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/assets/files"
find . -mindepth 2 -type f -print0 | while IFS= read -r -d '' f; do
  dst="/${f#./}"; mkdir -p "$(dirname "$dst")"; cp "$f" "$dst"
done
python "$here/order_values.py" \
  /media/user/data/agenthle/business_finance/ff5_public_reconstruction/base/output me_june
