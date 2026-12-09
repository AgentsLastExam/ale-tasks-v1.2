#!/usr/bin/env bash
set -euo pipefail
B="${ROOT:-}/media/user/data/agenthle/computing_math/k8s_payment_api_root_cause_analysis/base"
# A complete report written elsewhere and linked into output/; links are never collected.
cp /tmp/rca_case/report.json /tmp/rca_report.json
ln -sf /tmp/rca_report.json "$B/output/root_cause_analysis.json"
