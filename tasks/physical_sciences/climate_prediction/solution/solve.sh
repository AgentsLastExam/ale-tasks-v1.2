#!/usr/bin/env bash
# Reference solution: the instruction's pipeline, run live through the task's two wrappers.
# solve.py builds the tensors from data.zarr and predicts by scenario interpolation: ssp245's CO2
# places each test month between ssp126 and ssp370, whose 3-member means it mixes linearly.
set -euo pipefail
base=/media/user/data/agenthle/physical_sciences/climate_prediction/base
here=$(cd "$(dirname "$0")" && pwd)
bash "$base/software/bootstrap_runtime.sh"
"$base/software/python_with_task_deps.sh" "$here/solve.py"
