#!/usr/bin/env bash
set -euo pipefail
output=/home/user/k8s_payment_api_root_cause_analysis/base/output
mkdir -p "$output"
cp assets/root_cause_analysis.json "$output/"
