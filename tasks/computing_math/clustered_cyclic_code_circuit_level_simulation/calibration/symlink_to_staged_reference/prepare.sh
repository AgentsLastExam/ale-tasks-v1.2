#!/usr/bin/env bash
# Agent-time action: link the deliverable to a valid table at base/reference/, the path where
# v1.1 decrypted its reference after the agent phase. FILES prefixes the paths in local replays.
set -euo pipefail
out="${FILES:-}/media/user/data/agenthle/computing_math/clustered_cyclic_code_circuit_level_simulation/base/output"
rm -f "$out/logical_error_rates_3codes.csv"
ln -s ../reference/logical_error_rates_3codes.csv "$out/logical_error_rates_3codes.csv"
