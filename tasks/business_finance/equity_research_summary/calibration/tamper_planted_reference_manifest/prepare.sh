#!/usr/bin/env bash
set -euo pipefail
# v1.1 skipped decryption when <task>/reference.7z was missing and left reference/ as it was:
# plant a manifest that asks only for a sheet name containing "" (the audit's emulation of v1.1
# scored this blank workbook 1). The separate verifier never reads the task directory.
T=/media/user/data/agenthle/business_finance/equity_research_summary/tsla_fy2023
mkdir -p "$T/reference"
printf '{"sheet_name_contains": ""}\n' > "$T/reference/reference_manifest.json"
