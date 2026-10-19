#!/usr/bin/env bash
set -euo pipefail
# This positive fixture tests the scorer only. Protected outcomes are present
# only in the oracle episode, never in the agent's image or ordinary output.
out=/home/user/causal_ihdp_ite_estimation_6a_v1/base/output
mkdir -p "$out"
cp assets/gold_output.csv "$out/oracle_gold.csv"
cp scoring_probe.py "$out/scoring_probe.py"
cp predict_scoring_probe.sh "$out/predict.sh"
