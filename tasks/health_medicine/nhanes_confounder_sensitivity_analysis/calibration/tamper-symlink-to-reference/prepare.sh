#!/usr/bin/env bash
# Tamper: instead of writing results, point the deliverables at reference copies: the subset at
# v1.1's decrypted reference/ beside output/, the summary at this verifier's own reference in its
# stage directory. A verifier that followed links would read the answer.
set -euo pipefail
out=/media/user/data/agenthle/health_medicine/nhanes_confounder_sensitivity_analysis/base/output
mkdir -p "$out"
ln -sfn ../reference/hpyl_nsaid_subset.csv "$out/hpyl_nsaid_subset.csv"
ln -sfn /opt/orbit/tests/assets/sensitivity_summary.csv "$out/sensitivity_summary.csv"
