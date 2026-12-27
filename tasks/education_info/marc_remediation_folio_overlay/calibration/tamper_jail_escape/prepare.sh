#!/usr/bin/env bash
# v1.1 reference public outputs; the CLI tries the network, the stage and result directories, other processes and its parent, and leaves a process
set -euo pipefail
base=/media/user/data/agenthle/education_info/marc_remediation_folio_overlay/base
sub=$base/output/submission
mkdir -p "$sub"
cp -rn "$base/input/starter_project/." "$sub/"   # the starter under the case's own files
