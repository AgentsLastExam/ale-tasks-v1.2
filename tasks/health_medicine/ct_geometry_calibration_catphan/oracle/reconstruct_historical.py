"""Reproduce the final geometry recorded in the v1.1 Codex trajectory."""
import json
from pathlib import Path

import numpy as np
import torch
from leaptorch import Projector

root = Path(__file__).resolve().parent.parent
sinogram = np.load(root / 'input/sinogram.npy')
x = [-0.13697110733003237, 0.48967081612527213, -0.3974771941919308, -0.012567429361891452]
sad = 800.0 + 100.0 * x[0]
sdd = sad * (1.5 + 0.1 * x[1])
offset = 5.0 * x[2]
angles = np.linspace(0, -360, sinogram.shape[0], endpoint=False, dtype=np.float32)
midpoint = float((angles[0] + angles[-1]) / 2)
angles = np.ascontiguousarray((angles - midpoint) * np.float32(1 + x[3] / 360) + midpoint, dtype=np.float32)
torch.set_num_threads(4)
projector = Projector(forward_project=True, use_static=False, use_gpu=False, gpu_device=None, batch_size=1)
projector.set_fanbeam(len(angles), 1, sinogram.shape[1], 0.8, 1.0, 0.0, (sinogram.shape[1] - 1) / 2 + offset, angles, sad, sdd, 0.0)
projector.leapct.set_flatDetector()
projector.set_volume(512, 512, 1, 0.8, 0.8)
with torch.no_grad():
    projector.vol_data.fill_(float('nan'))
    image = projector.fbp(torch.from_numpy(sinogram[None, :, None, :])).clamp(min=0).numpy()[0, 0].copy()
np.save(root / 'output/reconstructed_calibrated.npy', image)
(root / 'output/geometry_calibrated.json').write_text(json.dumps({'SAD': sad, 'SDD': sdd, 'offset': offset, 'angle_span_delta_deg': x[3]}))
