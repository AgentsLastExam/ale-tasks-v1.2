#!/usr/bin/env bash
set -euo pipefail
output=/media/user/data/agenthle/business_finance/sec_10k_financial_parsing/base/output
mkdir -p "$output/workflow"
cp "$output"/run2_extractions/*.json "$output/workflow/"
printf '%s\n' 'cat "$(basename "$1" .pdf).json"' > "$output/workflow/run.sh"
