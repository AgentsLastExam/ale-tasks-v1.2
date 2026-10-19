#!/usr/bin/env bash
set -euo pipefail
output=/home/user/hst_acs_wfc_visit_reduction/base/output
mkdir -p "$output"
cp assets/reduce_visit.py "$output/reduce_visit.py"
