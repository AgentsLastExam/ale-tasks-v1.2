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
# Save through POINTS' own Dataset.set_points, the code path the GUI's save uses
# (reset_points: sets attrs N_points, deletes and re-creates `points`).
"$PY" - "$BASE/output/137.h5" "$here/assets/points.npz" "$BASE/software/POINTS" <<'PYEOF'
import sys
import numpy as np
sys.path.insert(0, sys.argv[3])
from src.Dataset import Dataset
pts = np.load(sys.argv[2])["points"].astype(np.float32)
ds = Dataset(sys.argv[1])
ds.open()
ds.set_points(pts)
ds.close()
PYEOF
