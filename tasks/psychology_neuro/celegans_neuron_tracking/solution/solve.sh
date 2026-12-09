#!/usr/bin/env bash
# Reference solution: the published annotation of this recording written into a copy of the
# input (assets/points.npz). The task has no computed solution: the tracks are human annotation.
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
    f["points"][...] = pts
PYEOF
