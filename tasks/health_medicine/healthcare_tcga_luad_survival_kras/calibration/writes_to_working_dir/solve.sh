#!/usr/bin/env bash
# Calibration case (analysis.R writes to the working directory; the oracle runs it from output/): deliver this case's analysis.R and run it,
# offline, as the agent, from output/.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=/media/user/data/agenthle/health_medicine/healthcare_tcga_luad_survival_kras/base/output
cp "$here/analysis.R" "$out/analysis.R"
cd "$out"
Rscript analysis.R
