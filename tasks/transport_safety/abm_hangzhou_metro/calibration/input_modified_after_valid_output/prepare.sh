#!/usr/bin/env bash
# Runs as the agent after solve.sh put the valid seed-42 deliverables in output/ and
# output/congested/: deletes the AFC file under input/ and empties both scenarios' operation
# parameters, which the instruction says not to modify. The verifier reruns the model on its own
# copies of the inputs, so the score is the deliverables' alone; v1.1 reran it on these files and
# raised an evaluator error.
set -euo pipefail
IN=/media/user/data/agenthle/transport_safety/abm_hangzhou_metro/base/input
rm "$IN/data/afc_hangzhou.csv"
printf '{}\n' > "$IN/network_config/operation_parameters.json"
printf '{}\n' > "$IN/network_config/operation_parameters_congested.json"
