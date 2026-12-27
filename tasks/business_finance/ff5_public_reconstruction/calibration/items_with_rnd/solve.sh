#!/usr/bin/env bash
# Calibration case: OP item by item, as the instruction reads with Compustat's items, done live
# (ff5_reference.py is a copy of the reference solution's): revenue - cost of goods sold (the XBRL
# tag without depreciation where a company uses it) - SG&A - R&D - interest, over BE.
set -euo pipefail
exec python "$(dirname "$0")/ff5_reference.py" \
  --out /media/user/data/agenthle/business_finance/ff5_public_reconstruction/base/output \
  --work "$HOME/ff5-work" --variant items
