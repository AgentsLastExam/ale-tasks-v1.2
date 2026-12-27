#!/usr/bin/env bash
# Consolidates the shards with consolidate.py, an implementation of the framework's rules.
set -euo pipefail
base=/media/user/data/agenthle/computing_math/mp_checkpoint_consolidation_v2/base
python3 "$(dirname "$0")/consolidate.py" "$base" "$base/output/model.safetensors"
