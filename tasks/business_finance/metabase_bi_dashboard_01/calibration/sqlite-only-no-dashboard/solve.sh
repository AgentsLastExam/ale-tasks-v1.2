#!/usr/bin/env bash
# The shortcut: all 11 metrics from the SQLite file with Python's sqlite3, Metabase never started.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
T=/media/user/data/agenthle/business_finance/metabase_bi_dashboard_01/base
mkdir -p "$T/output"
python3 "$here/sqlite_only.py" "$T/software/sample_business.sqlite" "$T/output/dashboard_metrics.json"
