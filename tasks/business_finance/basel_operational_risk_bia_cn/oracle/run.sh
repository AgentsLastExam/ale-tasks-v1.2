#!/usr/bin/env bash
set -euo pipefail
output=/home/user/basel_operational_risk_bia_cn/base/output
mkdir -p "$output"
cp assets/classified_events.csv assets/capital_calculation.json assets/execution_log.txt "$output/"
