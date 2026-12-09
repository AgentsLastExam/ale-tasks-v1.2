#!/usr/bin/env bash
# Reference solution, done live on this GPU, offline and as the agent: keep the 253,758
# Gaussians of highest opacity, fine-tune them 4,000 steps at full resolution on the 196 training
# views with the official Scene, renderer and loss (finetune.py), render the 29 holdout poses
# with the official render.py and save them as JPEG quality 95, and write the two JSON files
# with the record count. First it checks the environment as a run would use it: nvidia-smi,
# PyTorch's CUDA on this GPU and simple-knn's distCUDA2; it also runs metrics.py with the cached
# LPIPS weights (on the test split, whose visible photos are placeholders).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base=/media/user/data/agenthle/visual_media/compress_3dgs_scene_ply/base
ply=$base/output/point_cloud_30000_compressed.ply
work=$(mktemp -d)
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader
"$base/software/python_3dgs.sh" - <<'PY'
import torch
from simple_knn._C import distCUDA2
assert torch.cuda.is_available()
print(torch.__version__, torch.version.cuda, torch.cuda.get_device_name(0),
      torch.cuda.get_device_capability(0))
d = distCUDA2(torch.rand(1000, 3, device="cuda"))
assert d.shape == (1000,) and bool(torch.isfinite(d).all())
PY
python "$here/prune.py" "$base/input/scene/point_cloud_30000.ply" "$work/pruned.ply" opac20
"$base/software/python_3dgs.sh" "$here/finetune.py" "$base/input/scene" "$work/pruned.ply" "$ply" \
    4000 "$work"
bash "$here/render_views.sh" "$ply" "$base/output/rendered_test_views" 95 "$work"
python /opt/gaussian-splatting/metrics.py -m "$work/render_model" | grep -E 'PSNR|SSIM|LPIPS'
test -s "$work/render_model/results.json"
python "$here/write_reports.py" "$base/output"
rm -rf "$work"
