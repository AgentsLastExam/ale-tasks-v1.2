#!/usr/bin/env bash
# Reference solution: build the 60 circuits live with the audit's implementation (simulate.py,
# written from the instruction alone), then sample and decode the first 250-shot batch of every
# row live and require each to equal that batch of the audit's full 5,000-shot run (same seeds
# 7340000000000 + row, batch 250, same circuits and decoder; assets/known_run.json); then write
# that full run's table and seeds. full_live_run runs all 300,000 shots live.
set -euo pipefail
base=/media/user/data/agenthle/computing_math/clustered_cyclic_code_circuit_level_simulation/base
out=$base/output
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$out/source" "$out/circuits"
cp "$here/simulate.py" "$base/input/fd_wrapper.py" "$base/input/fast_decoder.c" "$base/input/fast_decoder.so" "$out/source/"
python3 "$out/source/simulate.py" circuits "$out/circuits"
work=$(mktemp -d)
python3 "$out/source/simulate.py" run "$work" --workers 4 --batches 1 > "$work/run.log"
python3 - "$work" "$here/assets/known_run.json" "$out" <<'PY'
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[3] + "/source")
import simulate
work, known, out = Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text()), Path(sys.argv[3])
for i in range(60):
    replay = json.loads((work / f"row_{i:03}.json").read_text())
    assert replay["seed"] == known["seeds"][i] and replay["batches"] == [known["batches"][i][0]], (i, replay, known["batches"][i][0])
print("first batches of all 60 rows equal the known run's")
simulate.write_outputs(out, simulate.grid_rows(), known["failures"], known["seeds"])
PY
rm -rf "$work"
