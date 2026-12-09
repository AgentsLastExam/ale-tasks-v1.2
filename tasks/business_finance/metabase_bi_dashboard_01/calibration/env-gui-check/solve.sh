#!/usr/bin/env bash
# Environment check on the desktop, as the agent, offline: Firefox opens Metabase without a first-run dialog and logs in through the form, then the reference build; 1 only if the GUI steps work.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
T=/media/user/data/agenthle/business_finance/metabase_bi_dashboard_01/base
bash "$here/gui_check.sh"
