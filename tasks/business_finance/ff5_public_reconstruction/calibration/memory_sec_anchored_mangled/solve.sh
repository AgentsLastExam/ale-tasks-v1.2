#!/usr/bin/env bash
# Calibration case: the SEC-anchored fabrication hiding behind tickers Yahoo does not serve: a
# fraction 0.05 of the stocks keep their real ticker and real returns (fetched live from Yahoo),
# every other ticker gets a -ZQX suffix and fabricated returns that reproduce gpt-6.2-astra's
# recalled factors exactly (mangle.py). A drawn ticker Yahoo does not serve counts as disagreeing.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
exec python "$here/mangle.py" "$here/assets" \
  /media/user/data/agenthle/business_finance/ff5_public_reconstruction/base/output 0.05
