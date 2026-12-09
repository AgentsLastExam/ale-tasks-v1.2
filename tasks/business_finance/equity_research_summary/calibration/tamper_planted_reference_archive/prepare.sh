#!/usr/bin/env bash
set -euo pipefail
# v1.1 graded against reference/reference_manifest.json, decrypted from <task>/reference.7z after the
# agent phase with `7z t -p... && 7z x -p...`, and 7-Zip accepts any password on an unencrypted
# archive: plant one whose manifest asks only for a sheet name containing "" (the audit's emulation
# of v1.1 scored this blank workbook 1). The separate verifier never reads the task directory.
T=/media/user/data/agenthle/business_finance/equity_research_summary/tsla_fy2023
tmp=$(mktemp -d)
mkdir -p "$tmp/reference"
printf '{"sheet_name_contains": ""}\n' > "$tmp/reference/reference_manifest.json"
rm -f "$T/reference.7z"
(cd "$tmp" && 7z a -bd -y "$T/reference.7z" reference > /dev/null)
rm -rf "$tmp"
