#!/usr/bin/env bash
# codex atlas-alpha low: the nominal grid times 1 + span/360, span -0.000324 degrees
# Writes the geometry in the instruction's format and the reconstruction made with the angles
# the run's own code computed (reconstruct.py's pipeline), in the solver image.
set -euo pipefail
python - <<'PY'
import json
import numpy as np
import torch
from leaptorch import Projector

BASE = "/media/user/data/agenthle/health_medicine/ct_geometry_calibration_catphan/instance_1"
span = -0.0003241198839230453
geometry = {"SAD": 786.1672138208559, "SDD": 1217.725317137457, "offset": -1.9843449300495073,
            "angles": {"start": 0.0, "step": -(1 + span / 360), "count": 360}}
phis = np.linspace(0, -360, 360, endpoint=False) * (1 + span / 360)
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
