#!/usr/bin/env bash
set -euo pipefail
output=/home/user/synthetic_causal_structure_inference/base/output
mkdir -p "$output"
cp assets/output_test_pos/submission.json "$output/"
