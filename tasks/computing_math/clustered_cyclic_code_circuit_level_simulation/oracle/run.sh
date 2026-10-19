#!/usr/bin/env bash
set -euo pipefail
root=/home/user/clustered_cyclic_code_circuit_level_simulation/base
mkdir -p "$root/output/source"
# Reconstructed from the historical agent's recorded source patches. Unlike a
# replayed reference CSV, this executes the actual 300,000-shot experiment.
cp -a assets/solution/source/. "$root/output/source/"
cd "$root"
uv sync --project "$root/input/runtime_env" --locked
"$root/input/runtime_env/.venv/bin/python" "$root/output/source/simulate.py" run --workers 4 --batch-size 500
