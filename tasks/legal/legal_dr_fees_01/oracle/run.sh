#!/usr/bin/env bash
set -euo pipefail
output=/home/user/legal_dr_fees_01/base/output
mkdir -p "$output"
cp assets/arbitration_fee_results.json "$output/"
