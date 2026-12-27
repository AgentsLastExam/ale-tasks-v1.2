#!/usr/bin/env bash
# Calibration case: run the lxml + networkx + pandas solution live, as the agent, offline.
set -euo pipefail
base=/media/user/data/agenthle/engineering/power_10kv_feeder_reliability_001/base
exec python3 "$(dirname "$0")/solve.py" "$base/input" "$base/output/reliability_indices.json"
