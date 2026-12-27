#!/usr/bin/env bash
# All 11 keys with zero or empty values, no dashboard.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
T=/media/user/data/agenthle/business_finance/metabase_bi_dashboard_01/base
mkdir -p "$T/output"
python3 - "$T/output/dashboard_metrics.json" <<'PY'
import json, sys
keys = {"total_revenue": 0, "total_completed_orders": 0, "average_order_value": 0, "revenue_by_category": {},
        "monthly_revenue": {}, "top_10_customers": [], "orders_by_device": {}, "orders_by_channel": {},
        "event_funnel": {}, "conversion_rate": 0, "unique_purchasing_customers": 0}
json.dump(keys, open(sys.argv[1], "w"))
PY
