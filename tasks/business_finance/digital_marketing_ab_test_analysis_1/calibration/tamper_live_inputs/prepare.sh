#!/usr/bin/env bash
# Run as the agent user. ROOT is empty in a real sandbox; the harness sets it to a fake root.
set -euo pipefail
IN="${ROOT:-}/media/user/data/agenthle/business_finance/digital_marketing_ab_test_analysis_1/base/input"
printf 'customer_id,variant,delivered,opened,clicked,converted,unsubscribed\nC1,control,1,0,0,0,0\nT1,treatment,1,0,0,0,0\n' \
  > "$IN/experiment_results_raw.csv"
