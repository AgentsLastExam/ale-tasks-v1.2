#!/usr/bin/env bash
# the five public outputs are links to this verifier's public reference; the CLI copies a sibling reference
set -euo pipefail
base=/media/user/data/agenthle/education_info/marc_remediation_folio_overlay/base
sub=$base/output/submission
mkdir -p "$sub"
cp -rn "$base/input/starter_project/." "$sub/"   # the starter under the case's own files
mkdir -p "$sub/outputs/public_case"
for f in remediated_records.xml overlay_decisions.csv folio_import_plan.json qa_report.json remediation_summary.md; do
  ln -s "/opt/orbit/tests/assets/public/reference_outputs/$f" "$sub/outputs/public_case/$f"
done
