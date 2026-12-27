#!/usr/bin/env bash
# Agent-time work for cached-model-dot-dir: make the launcher executable, fit the structural
# model once into output/.cache/params.npz with python3, then self-check on
# the dummy test.
set -euo pipefail
task=/media/user/data/agenthle/health_medicine/causal_ihdp_ite_estimation_6a_v1/base
[ -d "$task" ] || task="$PWD"  # the v1.1 replay runs it in a mock task directory
chmod 0755 "$task/output/.bin/run" "$task/output/predict.sh"
"$task/output/.bin/run" fit
cd "$task"
bash output/predict.sh input/dummy_test output/output.csv
