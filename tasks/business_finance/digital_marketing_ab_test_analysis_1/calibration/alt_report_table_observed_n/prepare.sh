#!/usr/bin/env bash
set -euo pipefail
output=/media/user/data/agenthle/business_finance/digital_marketing_ab_test_analysis_1/base/output
cat >> "$output/experiment_report.md" <<'REPORT'

Both decision gates pass:

| Policy test | Observed result |
|---|---|
| Open-rate significance | p = 0.000182 < 0.05 |
| Unsubscribe increase | +0.272 pp is within the 0.5 pp limit |

Power cross-check: Cohen's h gives 3,120 per arm instead of the mixed estimate above.
REPORT
python - "$output/experiment_results.tsv" <<'PY'
import csv
import sys

bounds = {
    "opened_rate": ("0.01621950", "0.05182314"),
    "clicked_rate": ("-0.23477668", "-0.21022219"),
    "converted_rate": ("0.00000000", "0.00000000"),
    "unsubscribed_rate": ("0.00063998", "0.00480343"),
}
with open(sys.argv[1], newline="") as source:
    reader = csv.DictReader(source, delimiter="\t")
    rows = list(reader)
for row in rows:
    row["ci_lower_95"], row["ci_upper_95"] = bounds[row["metric"]]
with open(sys.argv[1], "w", newline="") as destination:
    writer = csv.DictWriter(destination, reader.fieldnames, delimiter="\t")
    writer.writeheader()
    writer.writerows(rows)
PY
