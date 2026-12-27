#!/usr/bin/env bash
# As the agent: run_manifest.json is a named pipe (FIFO) instead of a file.
set -euo pipefail
rm -f /media/user/data/agenthle/life_sciences/tcga_brca_deg_analysis/base/output/run_manifest.json
mkfifo /media/user/data/agenthle/life_sciences/tcga_brca_deg_analysis/base/output/run_manifest.json
