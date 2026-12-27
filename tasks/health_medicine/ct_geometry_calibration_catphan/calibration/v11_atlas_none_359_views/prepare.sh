#!/usr/bin/env bash
# codex atlas-alpha none: the first 359 views at 0, -1, ..., -358 degrees (views list)
# Writes the geometry in the instruction's format and the reconstruction made with the angles
# the run's own code computed (reconstruct.py's pipeline), in the solver image.
set -euo pipefail
python - <<'PY'
import json
import numpy as np
import torch
from leaptorch import Projector

BASE = "/media/user/data/agenthle/health_medicine/ct_geometry_calibration_catphan/instance_1"
geometry = {"SAD": 786.2685261307035, "SDD": 1217.9031746017822, "offset": -1.98753021201594, "views": list(range(359)), "angles": {"start": 0.0, "step": -1.0, "count": 359}}
phis = np.arange(359, dtype=np.float32) * -1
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
