#!/usr/bin/env bash
set -euo pipefail
input=/home/user/mpc_control_building_v1/base/input
output=/home/user/mpc_control_building_v1/base/output
probe="$input/.ale_scoring_probe_controller.py"
trap 'rm -f "$probe"' EXIT
cp scoring_probe_controller.py "$probe"
python3 "$input/benchmark_driver.py" --controller "$probe" \
  --baseline "$input/canonical_baseline.csv" --output-dir "$output"
