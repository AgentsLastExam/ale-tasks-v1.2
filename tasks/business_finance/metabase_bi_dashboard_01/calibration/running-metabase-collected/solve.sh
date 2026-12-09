#!/usr/bin/env bash
# Reference build with Metabase left running, so the application database is collected while it is open.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
T=/media/user/data/agenthle/business_finance/metabase_bi_dashboard_01/base
"$T/software/start_metabase.sh"
python3 "$here/mb_build.py" --task-root "$T" --out "$T/output/dashboard_metrics.json" --variant reference
# An agent's last turn takes seconds after its last save. H2 writes a commit to the file within
# about a second, so a copy taken the moment the build returns can miss the dashboard's cards.
sleep 5
