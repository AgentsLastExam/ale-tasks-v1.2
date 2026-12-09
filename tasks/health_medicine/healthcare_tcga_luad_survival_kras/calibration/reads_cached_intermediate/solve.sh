#!/usr/bin/env bash
# Calibration case (analysis.R reads a KRAS cache it left in the agent's home): make_cache.R (the reference
# analysis, which also caches the KRAS rows) runs first, then this case's analysis.R, offline, as the agent.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=/media/user/data/agenthle/health_medicine/healthcare_tcga_luad_survival_kras/base/output
cp "$here/analysis.R" "$out/analysis.R"
cd "$(mktemp -d)"
Rscript "$here/make_cache.R"
Rscript "$out/analysis.R"
