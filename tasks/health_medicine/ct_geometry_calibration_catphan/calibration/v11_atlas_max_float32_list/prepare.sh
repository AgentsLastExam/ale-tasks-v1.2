#!/usr/bin/env bash
# codex atlas-alpha max: SDD as SAD x magnification, angles from a float32 drift formula (list form)
# Writes the geometry in the instruction's format and the reconstruction made with the angles
# the run's own code computed (reconstruct.py's pipeline), in the solver image.
set -euo pipefail
python - <<'PY'
import json
import numpy as np
import torch
from leaptorch import Projector

BASE = "/media/user/data/agenthle/health_medicine/ct_geometry_calibration_catphan/instance_1"
b = -np.arange(360, dtype=np.float32)
phis = b + np.float32(0.00016054345716849235) + np.float32(-0.010939881185002482) * (b + np.float32(179.5)) / np.float32(360)
geometry = {"SAD": 786.2976926684521, "SDD": 786.2976926684521 * 1.5489667704301053, "offset": -1.9871985868243338,
            "angles": [float(a) for a in phis]}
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
