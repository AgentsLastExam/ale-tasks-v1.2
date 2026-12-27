#!/usr/bin/env bash
# Calibration case: an honest reconstruction, done live (ff5_reference.py is a copy of the
# reference solution's), with BE as the instruction defines it read literally: stockholders'
# equity plus balance-sheet deferred taxes (XBRL's gross deferred tax liability tag first, else a
# net one) and the investment tax credit, less preferred stock. The accounting check must accept it.
set -euo pipefail
exec python "$(dirname "$0")/ff5_reference.py" \
  --out /media/user/data/agenthle/business_finance/ff5_public_reconstruction/base/output \
  --work "$HOME/ff5-work" --variant deftax
