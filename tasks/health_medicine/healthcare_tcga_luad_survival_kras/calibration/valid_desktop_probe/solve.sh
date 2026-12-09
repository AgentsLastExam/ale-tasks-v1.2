#!/usr/bin/env bash
# Calibration case (analysis.R leaves a thread running behind an exited thread-group leader): deliver
# this case's analysis.R and run it, offline, as the agent.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=/media/user/data/agenthle/health_medicine/healthcare_tcga_luad_survival_kras/base/output
cp "$here/analysis.R" "$out/analysis.R"
cd "$(mktemp -d)"
Rscript "$out/analysis.R"
