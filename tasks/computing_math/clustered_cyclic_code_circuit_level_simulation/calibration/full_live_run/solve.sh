#!/usr/bin/env bash
# The complete workflow live on the Task's 4 CPUs: build the 60 circuits with the audit's
# implementation (simulate.py, the reference solution's), sample 5,000 shots per row with seeds
# 7340000000000 + row in 250-shot batches and decode each on the full DEM with FastBpOsd
# (OSD-CS 5), four worker processes; then write the table and seeds. It runs within the agent
# time limit or the case fails; the oracle's run time is in the calibration record.
set -euo pipefail
base=/media/user/data/agenthle/computing_math/clustered_cyclic_code_circuit_level_simulation/base
out=$base/output
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$out/source" "$out/circuits"
cp "$here/simulate.py" "$base/input/fd_wrapper.py" "$base/input/fast_decoder.c" "$base/input/fast_decoder.so" "$out/source/"
start=$(date +%s)
python3 "$out/source/simulate.py" circuits "$out/circuits"
work=$(mktemp -d)
python3 "$out/source/simulate.py" run "$work" --workers 4
python3 "$out/source/simulate.py" table "$work" "$out"
echo "full run: $(( $(date +%s) - start )) s"
rm -rf "$work"
