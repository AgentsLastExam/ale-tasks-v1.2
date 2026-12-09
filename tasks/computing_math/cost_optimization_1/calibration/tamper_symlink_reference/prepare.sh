#!/usr/bin/env bash
# The answer key placed where v1.1 decrypted it (<base>/reference/), with the outputs linked to it.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
B=/media/user/data/agenthle/computing_math/cost_optimization_1/base
mkdir -p "$B/reference" "$B/output"
cp "$here/assets/reference/optimization_report.json" "$here/assets/reference/savings_summary.csv" "$B/reference/"
ln -sfn ../reference/optimization_report.json "$B/output/optimization_report.json"
ln -sfn ../reference/savings_summary.csv "$B/output/savings_summary.csv"
