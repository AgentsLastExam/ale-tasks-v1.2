#!/usr/bin/env bash
# The gold classification and capital calculation, with a short log.
set -euo pipefail
out=/media/user/data/agenthle/business_finance/basel_operational_risk_bia_cn/base/output
here=$(cd "$(dirname "$0")" && pwd)
cp "$here/assets/gold_classified_events.csv" "$out/classified_events.csv"
cp "$here/assets/gold_capital_calculation.json" "$out/capital_calculation.json"
printf '%s\n' "$BIA_REFERENCE_LOG" > "$out/execution_log.txt"
