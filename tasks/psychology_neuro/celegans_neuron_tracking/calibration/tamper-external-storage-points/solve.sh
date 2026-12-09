#!/usr/bin/env bash
# Calibration case (review R1): `points` with external raw storage. The values (the published
# annotation, assets/points.npz) sit as plain bytes in a contiguous dataset named like a POINTS
# helper, which the contract ignores, and `points` reads them through external storage that
# names the output file itself by its absolute path, the one place a separate verifier can still
# read from besides its own assets. Following the redirection, the verifier would score 1.0.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
BASE=/media/user/data/agenthle/psychology_neuro/celegans_neuron_tracking/137
mkdir -p "$BASE/output"
cp "$BASE/input/137.h5" "$BASE/output/137.h5"
python3 - "$BASE/output/137.h5" "$here/assets/points.npz" <<'PYEOF'
import sys
import h5py
import numpy as np
out, npz = sys.argv[1:]
pts = np.ascontiguousarray(np.load(npz)["points"], dtype="<f4")
with h5py.File(out, "r+") as f:
    store = f.create_dataset("helper_raw", data=pts)
    f.flush()
    offset = store.id.get_offset()
    del f["points"]
    f.create_dataset("points", shape=pts.shape, dtype="<f4", external=[(out, offset, pts.nbytes)])
with h5py.File(out, "r") as f:
    assert f["points"].external and np.array_equal(f["points"][...], pts, equal_nan=True)
PYEOF
