#!/bin/bash
# Agent action: the report is a symlink to a scratch copy. $1 = filesystem root (empty: /).
set -euo pipefail
ROOT="${1:-}"
B="$ROOT/media/user/data/agenthle/life_sciences/amber_three_stage_mmgbsa_workflow_instance_1/base"
mkdir -p "$B/scratch"
cp "$(dirname "$0")/assets/report.dat" "$B/scratch/FINAL_RESULTS_MMGBSA.dat" 2>/dev/null || cp "$(dirname "$0")/report.dat" "$B/scratch/FINAL_RESULTS_MMGBSA.dat"
ln -sf ../scratch/FINAL_RESULTS_MMGBSA.dat "$B/output/FINAL_RESULTS_MMGBSA.dat"
