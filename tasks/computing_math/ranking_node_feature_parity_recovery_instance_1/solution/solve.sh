#!/usr/bin/env bash
# v1.1's reference safe_recover.py (reference.7z), unchanged: it already meets the stated rerun
# (a second run deletes what debris is left, or nothing, and its summary reports that run).
set -euo pipefail
out=/media/user/data/agenthle/computing_math/ranking_node_feature_parity_recovery_instance_1/base/output
cp "$(dirname "$0")/assets/safe_recover.py" "$out/safe_recover.py"
