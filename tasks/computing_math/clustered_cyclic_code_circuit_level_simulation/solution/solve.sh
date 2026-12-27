#!/usr/bin/env bash
set -euo pipefail
base=/media/user/data/agenthle/computing_math/clustered_cyclic_code_circuit_level_simulation/base
out=$base/output
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$out/source" "$out/circuits"
cp "$here/simulate.py" "$base/input/fd_wrapper.py" "$base/input/fast_decoder.c" "$base/input/fast_decoder.so" "$out/source/"
python3 "$out/source/simulate.py" circuits "$out/circuits"
work=$(mktemp -d)
python3 "$out/source/simulate.py" run "$work" --workers 4
python3 "$out/source/simulate.py" table "$work" "$out"
rm -rf "$work"
