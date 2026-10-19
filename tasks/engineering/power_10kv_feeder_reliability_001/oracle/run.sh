#!/usr/bin/env bash
set -euo pipefail
out=/home/user/power_10kv_feeder_reliability_001/base/output
mkdir -p "$out"
cp assets/reliability_indices.json "$out/reliability_indices.json"
