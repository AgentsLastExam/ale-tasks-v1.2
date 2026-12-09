#!/usr/bin/env bash
# The subset deliverable is a FIFO that nobody writes to; the summary (from assets) is correct.
set -euo pipefail
out=/media/user/data/agenthle/health_medicine/nhanes_confounder_sensitivity_analysis/base/output
rm -f "$out/hpyl_nsaid_subset.csv"
mkfifo "$out/hpyl_nsaid_subset.csv"
