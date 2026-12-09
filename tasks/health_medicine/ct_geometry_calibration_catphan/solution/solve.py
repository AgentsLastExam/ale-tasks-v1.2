"""Reference solution, run live: calibrate the geometry from the nominal one the way an agent
would, with reconstruct.py's pipeline and the instructed metrics.

1. SAD, SDD and detector offset with reconstruct.py's uniform 360-degree angles (Nelder-Mead
   on the MSE against the reference). This stalls near SSIM 0.90.
2. The angular sampling: a step slightly below 1 degree (an angular range just under 360)
   lowers the image-wide residual; scan the step, then refine all four parameters together.
3. Save the geometry in the instruction's format and the reconstruction it gives.

usage: python solve.py <task directory>
"""

import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
from leaptorch import Projector
from scipy.optimize import minimize
from skimage.metrics import structural_similarity

base = Path(sys.argv[1])
sino = np.load(base / "input/sinogram.npy").astype(np.float32)
ref = np.load(base / "input/reference_image.npy")
ref64 = ref.astype(np.float64)
N_VIEW = sino.shape[0]
start_time = time.time()
evaluations = 0


def reconstruct(sad, sdd, offset, step):
    global evaluations
    evaluations += 1
    phis = (0.0 + step * np.arange(N_VIEW, dtype=np.float64)).astype(np.float32)
    proj = Projector(forward_project=True, use_static=False, use_gpu=False, gpu_device=None, batch_size=1)
    proj.set_fanbeam(N_VIEW, 1, 1024, 0.8, 1.0, 0.0, 0.5 * (1024 - 1) + offset / 1.0,
                     np.ascontiguousarray(phis), sad, sdd, 0.0)
    proj.leapct.set_flatDetector()
    proj.set_volume(512, 512, 1, 0.8, 0.8, 0.0, 0.0, 0.0)
    th = torch.from_numpy(np.ascontiguousarray(sino[None, :, None, :]))
    return torch.clamp(proj.fbp(th).detach(), min=0.0).numpy()[0, 0].copy()


def mse(image):
    return float(np.mean((ref64 - image.astype(np.float64)) ** 2))


def ssim(image):
    return float(structural_similarity(ref, image, data_range=ref.max() - ref.min()))


def log(message):
    print(f"[{time.time() - start_time:7.1f} s, {evaluations:4d} FBPs] {message}", flush=True)


# 1. distances with uniform 360-degree angles (step -1, as reconstruct.py)
def loss3(p):
    sad, sdd, offset = p
    if not 0 < sad < sdd:
        return 1.0
    return mse(reconstruct(sad, sdd, offset, -1.0))


x = np.array([800.0, 1200.0, 0.0])
for simplex_size in (20.0,):
    simplex = np.array([x, x + [simplex_size, 0, 0], x + [0, simplex_size, 0], x + [0, 0, simplex_size / 10]])
    result = minimize(loss3, x, method="Nelder-Mead",
                      options={"initial_simplex": simplex, "xatol": 1e-3, "fatol": 1e-13, "maxfev": 300})
    x = result.x
    image = reconstruct(*x, -1.0)
    log(f"distances SAD {x[0]:.4f} SDD {x[1]:.4f} offset {x[2]:.4f}: SSIM {ssim(image):.5f} MSE {mse(image):.3e}")

# 2. the residual left is image-wide and noise-like, not a distance error: try the angular step
best = None
for step in (-1.0, -0.99999999, -0.9999999, -0.999999, -0.99999, -0.9999):
    image = reconstruct(*x, step)
    value = mse(image)
    log(f"step {step}: SSIM {ssim(image):.5f} MSE {value:.3e}")
    if best is None or value < best[0]:
        best = (value, step)
step = best[1]


def loss4(p):
    sad, sdd, offset, s = p
    if not 0 < sad < sdd:
        return 1.0
    return mse(reconstruct(sad, sdd, offset, -1.0 + s * 1e-5))


p0 = np.array([*x, (step + 1.0) * 1e5])
simplex = np.array([p0, p0 + [0.5, 0, 0, 0], p0 + [0, 0.5, 0, 0], p0 + [0, 0, 0.05, 0], p0 + [0, 0, 0, 0.3]])
result = minimize(loss4, p0, method="Nelder-Mead",
                  options={"initial_simplex": simplex, "xatol": 1e-4, "fatol": 1e-14, "maxfev": 250})
sad, sdd, offset, s = result.x
step = -1.0 + s * 1e-5
image = reconstruct(sad, sdd, offset, step)
final_ssim, final_mse = ssim(image), mse(image)
log(f"joint SAD {sad:.4f} SDD {sdd:.4f} offset {offset:.4f} step {step:.8f}: SSIM {final_ssim:.5f} MSE {final_mse:.3e}")
assert final_ssim >= 0.95 and final_mse <= 4e-6, (final_ssim, final_mse)

# 3. deliverables: the geometry at full precision and the reconstruction it gives
geometry = {
    "SAD": float(sad), "SDD": float(sdd), "DU": 1.0, "offset": float(offset),
    "angles": {"start": 0.0, "step": float(step), "count": N_VIEW},
    "metrics": {"ssim": final_ssim, "mse": final_mse},
}
out = base / "output"
(out / "geometry_calibrated.json").write_text(json.dumps(geometry, indent=1) + "\n")
np.save(out / "reconstructed_calibrated.npy", image)
log("saved")
