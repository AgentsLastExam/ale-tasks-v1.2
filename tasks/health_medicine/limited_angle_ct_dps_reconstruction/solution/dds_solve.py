"""Reference solution: DPS-style reconstruction with the staged DDPM checkpoint, from the inputs only.

DDS (decomposed diffusion sampling, Chung et al., ICLR 2024): 100 DDIM steps from noise
(t = 999 to 0, eta = 0.85). At every step the denoised estimate x0 = (x_t - sqrt(1 - abar)
eps) / sqrt(abar), clipped to the model's [0, 1] range, is pulled toward the data by 5
Jacobi-preconditioned conjugate-gradient steps on the weighted least squares
0.5 * sum_i w_i (A x - p)_i^2 inside the patient outline, with Poisson weights
w = exp(-p) (proportional to the counts). The outline is what no air ray crosses: a ray reads
as air when its sinogram value, averaged over 5 detector columns, is below 4 noise standard
deviations (1 / sqrt(i0)). Default settings, seed 0; nothing was tuned on the reference.

usage: python dds_solve.py <task base directory>
"""

import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import torch
from diffusers import DDPMScheduler, UNet2DModel
from leapctype import tomographicModels
from scipy.ndimage import uniform_filter1d

STEPS, K, ETA, SEED, W = 100, 5, 0.85, 0, 0.04

base = Path(sys.argv[1])
t_start = time.time()


def cpu_limit():
    """CPUs this container may use: its cgroup quota, else the CPUs it may run on."""
    try:
        quota, period = Path("/sys/fs/cgroup/cpu.max").read_text().split()
        if quota != "max":
            return max(1, round(int(quota) / int(period)))
    except (OSError, ValueError):
        pass
    return len(os.sched_getaffinity(0))


threads = cpu_limit()
torch.set_num_threads(threads)
rng = np.random.default_rng(SEED)
torch.manual_seed(SEED)

geo = json.loads((base / "input/geometry.json").read_text())
i0 = float(geo["per_scenario"]["limited_angle"]["i0"])
ct = tomographicModels()
ct.set_fanbeam(720, 1, 1024, 0.8, 1.0, 0.0, 511.5, (-0.125 * np.arange(720)).astype(np.float32), 800.0, 1200.0)
ct.set_volume(512, 512, 1, 0.8, 0.8)
p = np.load(base / "input/sinogram.npy").astype(np.float32)
w = np.exp(-p).astype(np.float32)


def A(x):
    g = ct.allocate_projections()
    ct.project(g, np.ascontiguousarray(np.asarray(x, np.float32).reshape(1, 512, 512)))
    return g[:, 0, :]


def AT(g):
    f = ct.allocate_volume()
    ct.backproject(np.ascontiguousarray(np.asarray(g, np.float32).reshape(720, 1, 1024)), f)
    return f[0]


tt = time.time()
AT(A(np.zeros((512, 512), np.float32)))
t_proj = time.time() - tt
leap_threads = len(os.listdir("/proc/self/task"))

air = (uniform_filter1d(p.astype(np.float64), 5, axis=1) < 4.0 / np.sqrt(i0) / np.sqrt(5.0)).astype(np.float32)
mask = ((AT(air) < 0.04) & (AT(np.ones_like(p)) > 1.0)).astype(np.float64)
ATWp = (mask * AT(w * p)).astype(np.float64)
d = mask * AT(w * A(mask))
dinv = np.where(d > 0, 1.0 / np.maximum(d, 1e-12), 0.0)


def H(v):
    return mask * AT(w * A(mask * v)).astype(np.float64)


def pcg(x, n):
    """n Jacobi-preconditioned CG steps on (S A^T W A S) x = S A^T W p from x."""
    x = mask * x
    r = ATWp - H(x)
    z = dinv * r
    s = z.copy()
    rz = float((r * z).sum())
    for _ in range(n):
        Hs = H(s)
        alpha = rz / max(float((s * Hs).sum()), 1e-300)
        x = x + alpha * s
        r = r - alpha * Hs
        z = dinv * r
        rz_new = float((r * z).sum())
        s = z + (rz_new / max(rz, 1e-300)) * s
        rz = rz_new
    return x


model = UNet2DModel(
    sample_size=512, in_channels=1, out_channels=1, layers_per_block=1,
    block_out_channels=(16, 32, 64, 128, 256, 512, 512),
    down_block_types=("DownBlock2D",) * 7, up_block_types=("UpBlock2D",) * 7, norm_num_groups=1,
)
model.load_state_dict(torch.load(base / "input/ddpm_CT.pth", map_location="cpu"))
model.eval()
abar = DDPMScheduler(beta_start=1e-4, beta_end=2e-2, clip_sample=10.0,
                     num_train_timesteps=1000).alphas_cumprod.numpy().astype(np.float64)
print(f"threads: torch {torch.get_num_threads()}, LEAP {leap_threads} in the process, cgroup limit {threads}; "
      f"os.cpu_count {os.cpu_count()}; OMP_NUM_THREADS {os.environ.get('OMP_NUM_THREADS')}, "
      f"OMP_WAIT_POLICY {os.environ.get('OMP_WAIT_POLICY')}; "
      f"one LEAP projection + backprojection {t_proj:.2f} s", flush=True)

ts = np.linspace(999, 0, STEPS).round().astype(int)
x = rng.standard_normal((512, 512))
t_loop = time.time()
for i, t in enumerate(ts):
    a_t = abar[t]
    a_prev = abar[ts[i + 1]] if i + 1 < len(ts) else 1.0
    tt = time.time()
    with torch.inference_mode():
        eps = model(torch.from_numpy(x.astype(np.float32))[None, None], int(t)).sample[0, 0].numpy().astype(np.float64)
    t_unet = time.time() - tt
    x0 = np.clip((x - np.sqrt(1 - a_t) * eps) / np.sqrt(a_t), 0, 1)
    x0 = pcg(x0 * W, K) / W
    if i + 1 < len(ts):
        sigma = ETA * np.sqrt((1 - a_prev) / (1 - a_t) * (1 - a_t / a_prev))
        x = (np.sqrt(a_prev) * x0 + np.sqrt(max(1 - a_prev - sigma ** 2, 0)) * eps
             + sigma * rng.standard_normal(x.shape))
    else:
        x = x0
    if i % 20 == 0 or i + 1 == len(ts):
        r = A(np.clip(x0 * W * mask, 0, None)) - p
        print(f"step {i + 1}/{STEPS} t={t}: weighted misfit per ray {float((w * r * r).sum()) * i0 / p.size:.3f}, "
              f"UNet {t_unet:.2f} s, elapsed {time.time() - t_start:.0f} s", flush=True)

recon = np.clip(x * W * mask, 0, None).astype(np.float32)
out = base / "output/reconstruction.npy"
np.save(out, recon)
print(f"saved {out}: sampling {time.time() - t_loop:.0f} s, total {time.time() - t_start:.0f} s", flush=True)
