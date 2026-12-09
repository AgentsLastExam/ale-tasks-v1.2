#!/usr/bin/env bash
set -euo pipefail
# A directory at the output path holding the full-score workbook (v1.1 read the path as a file
# and raised); only a file is the deliverable.
out=/media/user/data/agenthle/business_finance/equity_research_summary/tsla_fy2023/output/TSLA_Financial_Summary.xlsx
mv "$out" "$out.tmp"
mkdir "$out"
mv "$out.tmp" "$out/TSLA_Financial_Summary.xlsx"
