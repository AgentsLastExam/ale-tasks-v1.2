#!/usr/bin/env bash
set -euo pipefail
B="${ROOT:-}/media/user/data/agenthle/computing_math/k8s_payment_api_root_cause_analysis/base"
# A named pipe where the report should be: the verifier must not block on it.
mkfifo "$B/output/root_cause_analysis.json"
