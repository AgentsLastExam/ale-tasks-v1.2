#!/usr/bin/env bash
# a FIFO planted at the deliverable path (no writer): skipped, never read, no hang
set -eu
BASE="${TASK_BASE:-/media/user/data/agenthle/life_sciences/zdock_hiv_dimer_interface_scoring_v1/base}"
rm -rf "$BASE/output/zdock_interface_scores.csv"
mkfifo "$BASE/output/zdock_interface_scores.csv"
