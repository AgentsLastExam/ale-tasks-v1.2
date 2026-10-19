#!/usr/bin/env bash
set -euo pipefail
output=/home/user/cost_optimization_1/base/output
mkdir -p "$output"
cp assets/{optimization_report.json,savings_summary.csv} "$output/"
