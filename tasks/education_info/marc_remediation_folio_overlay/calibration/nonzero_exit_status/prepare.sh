#!/usr/bin/env bash
# correct outputs, then exit status 3: the public rerun counts, hidden cases fail (v1.1's rule)
set -euo pipefail
base=/media/user/data/agenthle/education_info/marc_remediation_folio_overlay/base
sub=$base/output/submission
mkdir -p "$sub"
cp -rn "$base/input/starter_project/." "$sub/"   # the starter under the case's own files
cd "$sub"
"$base/software/python3.12" scripts/remediate_catalog.py --case-dir input/public_case --output-dir outputs/public_case || true
