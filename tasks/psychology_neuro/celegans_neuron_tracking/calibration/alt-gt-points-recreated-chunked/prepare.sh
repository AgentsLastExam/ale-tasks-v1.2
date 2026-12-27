#!/usr/bin/env bash
set -euo pipefail
#!/usr/bin/env bash
# Runs as the agent user. Builds output/137.h5 (1.6 GB) from the untouched input/137.h5 plus this
# case's points.npz; BASE, PY (and EVAL_ROOT) can be overridden for a local simulation.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
BASE="${BASE:-/media/user/data/agenthle/psychology_neuro/celegans_neuron_tracking/137}"
PY="${PY:-python3}"
mkdir -p "$BASE/output"
cp "$BASE/input/137.h5" "$BASE/output/137.h5"
"$PY" - "$BASE/output/137.h5" "$here/assets/points.npz" <<'PYEOF'
import sys
import h5py
import numpy as np
pts = np.load(sys.argv[2])["points"].astype(np.float32)
with h5py.File(sys.argv[1], "r+") as f:
    del f["points"]
    f.create_dataset("points", data=pts, chunks=(64, 31, 3), compression='gzip')
PYEOF
mkdir -p "$BASE/output/.runtime_state" && echo scratch > "$BASE/output/notes.txt"
