#!/usr/bin/env bash
# correct on the public case; stalls 600 s on any smaller batch (killed at 30 s)
set -euo pipefail
base=/media/user/data/agenthle/education_info/marc_remediation_folio_overlay/base
sub=$base/output/submission
mkdir -p "$sub"
cp -rn "$base/input/starter_project/." "$sub/"   # the starter under the case's own files
cd "$sub"
"$base/software/python3.12" scripts/remediate_catalog.py --case-dir input/public_case --output-dir outputs/public_case
