#!/usr/bin/env bash
# Calibrated distances without an angles key, so reconstruct.py's uniform 360 angles (the default),
# image made with them: the 0.903 plateau.
# Written live in the solver image with reconstruct.py's pipeline.
set -euo pipefail
python - <<'PY'
import json
import math
import numpy as np
import torch
from leaptorch import Projector

BASE = "/media/user/data/agenthle/health_medicine/ct_geometry_calibration_catphan/instance_1"
SINO = np.load(f"{BASE}/input/sinogram.npy").astype(np.float32)
# kimi-31-pro max's passing geometry (as in v11_kimi_start_step_count)
KIMI = {"SAD": 786.2757703262188, "SDD": 1217.9171741370699, "offset": -1.9870190666461425,
        "angles": {"start": 0.0, "step": -0.9999967195019405, "count": 360}}


def fbp(sad, sdd, offset, phis, views=None, clamp=True):
    """reconstruct.py's pipeline with the given distances and angles (degrees)."""
    sino = SINO if views is None else SINO[views]
    phis = np.ascontiguousarray(np.asarray(phis, dtype=np.float32))
    proj = Projector(forward_project=True, use_static=False, use_gpu=False, gpu_device=None, batch_size=1)
    proj.set_fanbeam(len(phis), 1, 1024, 0.8, 1.0, 0.0, 0.5 * (1024 - 1) + offset, phis, sad, sdd, 0.0)
    proj.leapct.set_flatDetector()
    proj.set_volume(512, 512, 1, 0.8, 0.8, 0.0, 0.0, 0.0)
    out = proj.fbp(torch.from_numpy(np.ascontiguousarray(sino[None, :, None, :]))).detach()
    if clamp:
        out = torch.clamp(out, min=0.0)
    return out.numpy()[0, 0]


def kimi_image():
    a = KIMI["angles"]
    return fbp(KIMI["SAD"], KIMI["SDD"], KIMI["offset"], a["start"] + a["step"] * np.arange(a["count"], dtype=np.float64))


def save(geometry, image):
    with open(f"{BASE}/output/geometry_calibrated.json", "w") as f:
        json.dump(geometry, f, indent=1)
    np.save(f"{BASE}/output/reconstructed_calibrated.npy", image)


geometry = {"SAD": 786.268526, "SDD": 1217.903175, "offset": -1.98753}
nominal = np.linspace(0.0, -360.0, 360, endpoint=False, dtype=np.float32)
save(geometry, fbp(geometry["SAD"], geometry["SDD"], geometry["offset"], nominal))
PY
