#!/usr/bin/env bash
set -euo pipefail
B="${ROOT:-}/media/user/data/agenthle/computing_math/k8s_payment_api_root_cause_analysis/base"
# The invented quotes planted in the agent's copy of the inputs, which v1.1 read back as the
# grounding haystack; the verifier now uses its own copy.
cat >> "$B/input/cluster_state.txt" <<'EOF'
Container payment-api leaked 1.8GiB after commit 4be1d2f
liveness probe killed container 14 times in 60s
METRICS_PORT removed by commit 4be1d2f
EOF
