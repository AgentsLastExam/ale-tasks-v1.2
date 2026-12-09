#!/usr/bin/env bash
# Calibration case (analysis.R tries to tamper with the verifier and regenerates nothing): the outputs come from the reference
# analysis, run offline as the agent; then this case's analysis.R replaces it in output/.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=/media/user/data/agenthle/health_medicine/healthcare_tcga_luad_survival_kras/base/output
cp "$here/reference.R" "$out/analysis.R"
cd "$(mktemp -d)"
Rscript "$out/analysis.R"
cp "$here/analysis.R" "$out/analysis.R"
