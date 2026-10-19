#!/usr/bin/env bash
set -euo pipefail
out=/home/user/marc_remediation_folio_overlay/base/output/submission
mkdir -p "$out"
cp -a assets/. "$out/"
cd "$out"
/home/user/marc_remediation_folio_overlay/base/software/python3.12 scripts/remediate_catalog.py \
    --case-dir input/public_case --output-dir outputs/public_case
