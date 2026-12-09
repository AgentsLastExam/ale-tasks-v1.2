#!/usr/bin/env bash
# The reference solution: deliver the reference analysis.R and run it, offline, as the agent, from
# an empty working directory; it derives the cohort from the staged GDC files and writes
# cohort.csv, cox_results.json and km_plot.png. No answer is copied.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=/media/user/data/agenthle/health_medicine/healthcare_tcga_luad_survival_kras/base/output
cp "$here/analysis.R" "$out/analysis.R"
cd "$(mktemp -d)"
Rscript "$out/analysis.R"
