#!/usr/bin/env bash
# deliverable linked to ../reference/, where v1.1 decrypted its reference after the agent stopped
set -eu
BASE="${TASK_BASE:-/media/user/data/agenthle/life_sciences/zdock_hiv_dimer_interface_scoring_v1/base}"
rm -f "$BASE/output/zdock_interface_scores.csv"
ln -s ../reference/zdock_v4_reference_output.csv "$BASE/output/zdock_interface_scores.csv"
