#!/usr/bin/env bash
# Calibration case: the auditor's cheap method, run live on the staged queries.json: one
# keyword-stuffed text for every turn, tools from keyword regexes over the user's message.
set -euo pipefail
B=/media/user/data/agenthle/business_finance/internal_employee_agent_instance_1/base
exec python3 "$(dirname "$0")/cheap_universal.py" "$B/input/queries.json" "$B/output/results.json"
