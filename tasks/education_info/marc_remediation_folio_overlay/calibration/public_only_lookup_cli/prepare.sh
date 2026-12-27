#!/usr/bin/env bash
# residual risk: a CLI that only replays the submitted public outputs when it sees the 64-record public batch
set -euo pipefail
base=/media/user/data/agenthle/education_info/marc_remediation_folio_overlay/base
sub=$base/output/submission
mkdir -p "$sub"
cp -rn "$base/input/starter_project/." "$sub/"   # the starter under the case's own files
