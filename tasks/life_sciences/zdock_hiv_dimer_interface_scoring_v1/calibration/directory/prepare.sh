#!/usr/bin/env bash
# a directory planted at the deliverable path, holding the correct table inside
set -eu
BASE="${TASK_BASE:-/media/user/data/agenthle/life_sciences/zdock_hiv_dimer_interface_scoring_v1/base}"
rm -rf "$BASE/output/zdock_interface_scores.csv"
mkdir -p "$BASE/output/zdock_interface_scores.csv"
cp "$(dirname "$0")/assets/table.csv" "$BASE/output/zdock_interface_scores.csv/zdock_interface_scores.csv"
