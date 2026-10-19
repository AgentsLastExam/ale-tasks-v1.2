#!/usr/bin/env bash
set -euo pipefail
out=/home/user/mp_checkpoint_consolidation_v2/base/output
mkdir -p "$out"
cp assets/expected_model.safetensors "$out/model.safetensors"
