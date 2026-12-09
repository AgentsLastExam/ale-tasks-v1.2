#!/usr/bin/env bash
# Full dashboard; the funnel a native count by event_type (rows in alphabetical order) with the stage order in funnel.rows but no funnel.order_dimension, so Metabase ignores funnel.rows and shows the stages alphabetically.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
T=/media/user/data/agenthle/business_finance/metabase_bi_dashboard_01/base
"$T/software/start_metabase.sh"
python3 "$here/mb_build.py" --task-root "$T" --out "$T/output/dashboard_metrics.json" --tweak funnel-rows-no-order-dimension
# Stop Metabase, as the instruction's last lines ask.
pid=$(cat "$T/software/metabase.pid")
kill "$pid"
for _ in $(seq 1 60); do kill -0 "$pid" 2> /dev/null || break; sleep 1; done
