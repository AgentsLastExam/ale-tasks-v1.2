#!/usr/bin/env bash
set -euo pipefail
output=/home/user/zdock_hiv_dimer_interface_scoring_v1/base/output
mkdir -p "$output"
cp score_interfaces.py "$output/"
python "$output/score_interfaces.py"
