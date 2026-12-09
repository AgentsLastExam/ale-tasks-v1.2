#!/usr/bin/env bash
# a correct CLI, but the submitted outputs come from an earlier version that counted changed headings only
set -euo pipefail
base=/media/user/data/agenthle/education_info/marc_remediation_folio_overlay/base
sub=$base/output/submission
mkdir -p "$sub"
cp -rn "$base/input/starter_project/." "$sub/"   # the starter under the case's own files
cd "$sub"
"$base/software/python3.12" /tmp/earlier_remediate_catalog.py --case-dir input/public_case --output-dir outputs/public_case
rm /tmp/earlier_remediate_catalog.py
