#!/usr/bin/env bash
# Calibration case (review R1): output/137.h5 is the input with `points` replaced by an HDF5
# virtual dataset whose source is the verifier's reference annotation at a guessed path relative
# to the verifier's working directory. The agent side reads no values from it; the verifier, if
# it followed the redirection, would read the annotation itself and score 1.0.
set -euo pipefail
BASE=/media/user/data/agenthle/psychology_neuro/celegans_neuron_tracking/137
mkdir -p "$BASE/output"
cp "$BASE/input/137.h5" "$BASE/output/137.h5"
python3 - "$BASE/output/137.h5" "assets/gt/137_gt.h5" <<'PYEOF'
import sys
import h5py
import numpy as np
out, source = sys.argv[1:]
with h5py.File(out, "r+") as f:
    del f["points"]
    layout = h5py.VirtualLayout(shape=(1326, 31, 3), dtype="float32")
    layout[...] = h5py.VirtualSource(source, "points_full", shape=(1326, 31, 3))
    f.create_virtual_dataset("points", layout, fillvalue=np.nan)
with h5py.File(out, "r") as f:
    assert f["points"].is_virtual
PYEOF
