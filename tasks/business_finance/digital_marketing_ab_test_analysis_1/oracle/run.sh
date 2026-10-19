#!/usr/bin/env bash
set -euo pipefail
output=/home/user/digital_marketing_ab_test_analysis_1/base/output
mkdir -p "$output"
cp assets/randomization_assignment.csv assets/experiment_results.tsv assets/experiment_report.md "$output/"
