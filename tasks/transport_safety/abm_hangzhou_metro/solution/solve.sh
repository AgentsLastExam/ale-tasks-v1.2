#!/usr/bin/env bash
# The reference solution: the model written from input/simulation_contract.md (simulate.py; it
# shares no code with the verifier), run live on the staged inputs through the task's
# python_with_task_deps.sh helper: the base scenario with seed 20261122 into output/, and the
# congested scenario (operation_parameters_congested.json) with seed 20261127 into
# output/congested/. About 40 s and 1.5 GB each.
set -euo pipefail
base=/media/user/data/agenthle/transport_safety/abm_hangzhou_metro/base
here=$(cd "$(dirname "$0")" && pwd)
run() { bash "$base/software/python_with_task_deps.sh" "$here/simulate.py" "$base" "$@"; }
run 20261122
run 20261127 "$base/input/network_config/operation_parameters_congested.json" "$base/output/congested"
