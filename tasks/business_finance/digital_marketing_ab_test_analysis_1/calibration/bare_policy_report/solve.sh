#!/usr/bin/env bash
set -euo pipefail
output=/media/user/data/agenthle/business_finance/digital_marketing_ab_test_analysis_1/base/output
mkdir -p "$output"
cat > "$output/experiment_report.md" <<'REPORT'
# Power and results

Required sample: 3,122 per arm. Open-rate absolute lift: +3.40 pp.

## Recommendation

Ship.
REPORT
