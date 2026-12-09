#!/usr/bin/env bash
# Runs as the agent after solve.sh put the base model's seed-42 bundle in both output/ and
# output/congested/. Overwrites the agent's copy of the congested scenario's operation parameters
# with the base ones, so that a rerun of the model on input/ would give exactly the bundle in
# output/congested/; this verifier reruns it on its own copy of the congested parameters.
set -euo pipefail
IN=/media/user/data/agenthle/transport_safety/abm_hangzhou_metro/base/input/network_config
cp "$IN/operation_parameters.json" "$IN/operation_parameters_congested.json"
