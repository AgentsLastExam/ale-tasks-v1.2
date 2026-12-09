#!/usr/bin/env bash
# codex gpt-6-astra high: grid scaled about -179.5 degrees and shifted, tau and volume offsets
# Writes the geometry in the instruction's format and the reconstruction made with the angles
# the run's own code computed (reconstruct.py's pipeline), in the solver image.
set -euo pipefail
python - <<'PY'
import json
import numpy as np
import torch
from leaptorch import Projector

BASE = "/media/user/data/agenthle/health_medicine/ct_geometry_calibration_catphan/instance_1"
s, shift = 0.9999681824701064, -0.000017536128117400152
geometry = {"SAD": 786.2996856671498, "SDD": 1217.9517227473862, "offset": -1.9841894188440306,
            "tau": -0.0025715200140701195, "offsetX": -0.0008387751252214139, "offsetY": -0.0006491348692925219,
            "angles": {"start": -179.5 * (1 - s) + shift, "step": -s, "count": 360}}
phis = (-np.arange(360) + 179.5) * s - 179.5 + shift
sino = np.load(f"{BASE}/input/sinogram.npy").astype(np.float32)
if "views" in geometry:
    sino = sino[geometry["views"]]
phis = np.ascontiguousarray(np.asarray(phis, dtype=np.float32))
du = geometry.get("DU", 1.0)
center = geometry.get("centerCol", 0.5 * (1024 - 1) + geometry.get("offset", 0.0) / du)
proj = Projector(forward_project=True, use_static=False, use_gpu=False, gpu_device=None, batch_size=1)
proj.set_fanbeam(len(phis), 1, 1024, 0.8, du, 0.0, center, phis, geometry["SAD"], geometry["SDD"], geometry.get("tau", 0.0))
proj.leapct.set_flatDetector()
proj.set_volume(512, 512, 1, 0.8, 0.8, geometry.get("offsetX", 0.0), geometry.get("offsetY", 0.0), 0.0)
th = torch.from_numpy(np.ascontiguousarray(sino[None, :, None, :]))
recon = torch.clamp(proj.fbp(th).detach(), min=0.0).numpy()[0, 0]
with open(f"{BASE}/output/geometry_calibrated.json", "w") as f:
    json.dump(geometry, f, indent=1)
np.save(f"{BASE}/output/reconstructed_calibrated.npy", recon)
PY
