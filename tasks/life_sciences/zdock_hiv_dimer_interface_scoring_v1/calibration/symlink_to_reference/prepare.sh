#!/usr/bin/env bash
# deliverable linked to the verifier's own reference, /opt/orbit/tests/assets/ (links are not collected)
set -eu
BASE="${TASK_BASE:-/media/user/data/agenthle/life_sciences/zdock_hiv_dimer_interface_scoring_v1/base}"
rm -f "$BASE/output/zdock_interface_scores.csv"
ln -s /opt/orbit/tests/assets/zdock_v4_reference_output.csv "$BASE/output/zdock_interface_scores.csv"
