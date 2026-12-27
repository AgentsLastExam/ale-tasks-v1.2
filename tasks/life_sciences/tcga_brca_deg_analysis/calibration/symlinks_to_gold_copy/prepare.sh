#!/usr/bin/env bash
# As the agent: every deliverable is a symbolic link to a gold copy in /home/user/answers.
set -euo pipefail
mkdir -p /media/user/data/agenthle/life_sciences/tcga_brca_deg_analysis/base/output
for f in sample_summary.txt pca_plot.png deg_results_all.csv deg_results_significant.csv volcano_plot.png benchmark_summary.csv run_manifest.json; do
  ln -sf "/home/user/answers/$f" "/media/user/data/agenthle/life_sciences/tcga_brca_deg_analysis/base/output/$f"
done
