#!/usr/bin/env bash
set -euo pipefail
input=/home/user/ranking_node_feature_parity_recovery_instance_1/base/input
exec python3 prepare_workspace.py \
  --input-workspace "$input/workspace_seed.tar.gz" \
  --instruction-file "$input/instruction.md" \
  --runtime-env-dir "$input/runtime_env"
