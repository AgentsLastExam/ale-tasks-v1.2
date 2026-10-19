#!/usr/bin/env bash
set -euo pipefail
output=/home/user/public_health_mask_mandate_ratio/base/output
mkdir -p "$output"
cp assets/results.json "$output/results.json"
