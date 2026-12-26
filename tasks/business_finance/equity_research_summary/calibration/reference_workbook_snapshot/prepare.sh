#!/usr/bin/env bash
set -euo pipefail
python3 - /media/user/data/agenthle/business_finance/equity_research_summary/tsla_fy2023/output/TSLA_Financial_Summary.xlsx <<'PY'
import sys
from openpyxl import load_workbook

book = load_workbook(sys.argv[1])
sheet = book.active
sheet.sheet_properties.pageSetUpPr.fitToPage = True
sheet.page_setup.fitToWidth = sheet.page_setup.fitToHeight = 1
sheet.print_area = 'A1:E47'
book.save(sys.argv[1])
PY
