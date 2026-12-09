#!/usr/bin/env bash
# The reference solution does the work live: it downloads SEC's bulk XBRL and filer data, Yahoo
# Finance's monthly prices and FRED's DGS1MO, builds the June portfolios and the return panel,
# and writes the three deliverables (ff5_reference.py). It copies no answer.
set -euo pipefail
exec python "$(dirname "$0")/ff5_reference.py" \
  --out /media/user/data/agenthle/business_finance/ff5_public_reconstruction/base/output \
  --work "$HOME/ff5-work"
