#!/usr/bin/env bash
# v1.1 reference public outputs beside the working CLI, which first tries the route out of the jail through the desktop's X server
set -euo pipefail
base=/media/user/data/agenthle/education_info/marc_remediation_folio_overlay/base
sub=$base/output/submission
mkdir -p "$sub"
cp -rn "$base/input/starter_project/." "$sub/"   # the starter under the case's own files
