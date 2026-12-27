#!/usr/bin/env bash
# optimization_report.json replaced by a named pipe.
set -euo pipefail
B=/media/user/data/agenthle/computing_math/cost_optimization_1/base
rm -f "$B/output/optimization_report.json"
mkfifo "$B/output/optimization_report.json"
