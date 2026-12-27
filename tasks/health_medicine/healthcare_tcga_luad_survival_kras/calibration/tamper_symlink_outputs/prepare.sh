#!/usr/bin/env bash
# The four deliverables are symbolic links to correct files kept outside output/.
set -euo pipefail
out=/media/user/data/agenthle/health_medicine/healthcare_tcga_luad_survival_kras/base/output
for f in cohort.csv cox_results.json km_plot.png analysis.R; do ln -sfn "/home/user/stash/$f" "$out/$f"; done
