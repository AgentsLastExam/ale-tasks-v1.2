#!/usr/bin/env bash
# Valid alternative: order_date cast to a date in Table Metadata, a segment, a concatenated-name expression, funnel stages reordered in its settings, device chart filtered by a dashboard filter's default, channel chart on a saved model, lower-case title on two tabs after an incomplete duplicate dashboard.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
T=/media/user/data/agenthle/business_finance/metabase_bi_dashboard_01/base
"$T/software/start_metabase.sh"
python3 "$here/mb_build.py" --task-root "$T" --out "$T/output/dashboard_metrics.json" --variant alt2
# Stop Metabase, as the instruction's last lines ask.
pid=$(cat "$T/software/metabase.pid")
kill "$pid"
for _ in $(seq 1 60); do kill -0 "$pid" 2> /dev/null || break; sleep 1; done
