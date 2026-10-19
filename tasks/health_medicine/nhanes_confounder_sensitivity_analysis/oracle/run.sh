#!/usr/bin/env bash
set -euo pipefail
output=/home/user/nhanes_confounder_sensitivity_analysis/base/output
mkdir -p "$output"
cp assets/{hpyl_nsaid_subset.csv,sensitivity_summary.csv} "$output/"
