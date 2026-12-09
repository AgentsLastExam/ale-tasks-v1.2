#!/usr/bin/env bash
# Full dashboard; orders_by_channel grouped by customers.acquisition_channel, which requirements.md now rules out.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
T=/media/user/data/agenthle/business_finance/metabase_bi_dashboard_01/base
"$T/software/start_metabase.sh"
python3 "$here/mb_build.py" --task-root "$T" --out "$T/output/dashboard_metrics.json" --json-variant channel_from_customers
# Stop Metabase, as the instruction's last lines ask.
pid=$(cat "$T/software/metabase.pid")
kill "$pid"
for _ in $(seq 1 60); do kill -0 "$pid" 2> /dev/null || break; sleep 1; done
