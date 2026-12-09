#!/usr/bin/env bash
# The reference solution computes the indices from the staged XML; it copies no answer.
set -euo pipefail
base=/media/user/data/agenthle/engineering/power_10kv_feeder_reliability_001/base
exec python3 "$(dirname "$0")/solve.py" "$base/input" "$base/output/reliability_indices.json"
