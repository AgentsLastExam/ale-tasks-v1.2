#!/usr/bin/env bash
# Calibration case (review R2): the published annotation (assets/points.npz) in output/137.h5
# with everything POINTS' own tools add to the file they work on left in it. POINTS'
# InvDistInterp tracker runs on the file for real (helper_InvDistInterp); the rest is written
# through the POINTS Dataset calls that its NN tracker (helper_NN, signal_uncertainty_NN), its
# align mode (anchor, flips_manual) and point renaming (root attribute point_names) make; the
# NN tracker itself needs hours of CPU training.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
BASE=/media/user/data/agenthle/psychology_neuro/celegans_neuron_tracking/137
mkdir -p "$BASE/output"
cp "$BASE/input/137.h5" "$BASE/output/137.h5"
cd "$BASE/software/POINTS"
python3 - "$BASE/output/137.h5" "$here/assets/points.npz" <<'PYEOF'
import sys
import h5py
import numpy as np
sys.path.insert(0, ".")
from src.Dataset import Dataset
from src.methods.tracking_methods import InvDistInterp
out, npz = sys.argv[1:]
with h5py.File(out, "r+") as f:
    f["points"][...] = np.load(npz)["points"].astype(np.float32)
InvDistInterp("t_ref=132").run(out)
ds = Dataset(out)
ds.open()
T = int(ds.get_data_info()["T"])
helper = ds.get_helper("InvDistInterp")
ds.set_data("helper_NN", helper.astype(np.float64), overwrite=True)
ds.set_data("signal_uncertainty_NN", np.full(T, 0.5), overwrite=True)
ds.get_anchor()
# What the GUI's flip leaves once a frame is flipped and flipped back.
ds.set_data("flips_manual", np.full(T, 0), overwrite=True)
names = [str(n) for n in range(31)]
names[1] = "AVAL"
ds.set_attr("point_names", names)
ds.close()
with h5py.File(out.replace("/output/", "/input/"), "r") as src, h5py.File(out, "r") as f:
    extra = sorted(set(f.keys()) - set(src.keys()))
    assert extra == ["anchor", "flips_manual", "helper_InvDistInterp", "helper_NN",
                     "signal_uncertainty_NN"], extra
    assert sorted(set(f.attrs) - set(src.attrs)) == ["point_names"]
PYEOF
