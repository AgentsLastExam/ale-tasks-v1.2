#!/usr/bin/env bash
# JSON {} and no dashboard.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
T=/media/user/data/agenthle/business_finance/metabase_bi_dashboard_01/base
mkdir -p "$T/output"
echo "{}" > "$T/output/dashboard_metrics.json"
