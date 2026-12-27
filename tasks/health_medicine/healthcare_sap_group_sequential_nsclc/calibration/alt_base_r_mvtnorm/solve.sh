#!/usr/bin/env bash
# Calibration case: put this case's final state in place (assets/files mirrors absolute paths),
# then run prepare.sh, further actions an agent could take, when there is one.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
if [ -d "$here/assets/files" ]; then
  cd "$here/assets/files"
  find . -mindepth 2 -type f -print0 | while IFS= read -r -d '' f; do
    dst="/${f#./}"; mkdir -p "$(dirname "$dst")"; cp "$f" "$dst"
  done
fi
if [ -f "$here/prepare.sh" ]; then bash "$here/prepare.sh"; fi
output=/media/user/data/agenthle/health_medicine/healthcare_sap_group_sequential_nsclc/base/output
printf '\n%s\n' 'Rounding accrual to the nearest month is a planning approximation. This enrolment falls short of the target in expected deaths by study end; the reported power is for the event target, not a guarantee under the rounded plan.' >> "$output/SAP.md"
