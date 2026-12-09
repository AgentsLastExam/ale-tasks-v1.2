#!/usr/bin/env bash
# Build check, run offline as the agent with a scratch HOME: the runtime the instruction names
# imports through its entry points, LPIPS loads its cached weights without the network, the
# console tools are on PATH, and the task directory is as staged. The GPU parts (rendering,
# training) run in the reference solution's calibration case.
set -euo pipefail
base=$1
cd /tmp
start=$(mktemp)

test "$(id -un)" = user
command -v python python3 pip jq 7z file xxd /usr/bin/time >/dev/null

python - <<'EOF'
import numpy, PIL, plyfile, scipy, torch, torchvision, tqdm, lpips
from importlib.metadata import version
assert torch.__version__ == "2.7.0+cu128", torch.__version__
assert torchvision.__version__ == "0.22.0+cu128", torchvision.__version__
assert torch.version.cuda == "12.8", torch.version.cuda
for name in ("numpy", "pillow", "plyfile", "tqdm", "lpips", "scipy", "diff_gaussian_rasterization",
             "simple_knn"):
    print(name, version(name))
assert torch.get_num_threads() == 8, torch.get_num_threads()
EOF

"$base/software/python_3dgs.sh" - <<'EOF'
import torch
from gaussian_renderer import render, GaussianModel
from scene import Scene
from arguments import ModelParams, PipelineParams
from diff_gaussian_rasterization import GaussianRasterizationSettings, GaussianRasterizer
import simple_knn._C
from lpipsPyTorch import lpips
x = torch.rand(1, 3, 64, 64)
y = torch.rand(1, 3, 64, 64)
for net in ("vgg", "alex", "squeeze"):
    print("lpipsPyTorch", net, float(lpips(x, y, net_type=net)))
import lpips as lpips_package
package = lpips_package.LPIPS(net="vgg", verbose=False)
print("lpips package vgg", float(package(x * 2 - 1, y * 2 - 1)))
model = GaussianModel(3)
print("GaussianModel ok", model.max_sh_degree)
EOF
"$base/software/render_3dgs.sh" --help >/dev/null
python /opt/gaussian-splatting/train.py --help >/dev/null 2>&1 || {
    # train.py --help prints its options (metrics.py selects cuda:0 first: GPU case).
    echo "train.py --help failed" >&2; exit 1; }

# Nothing above wrote into the shared caches: the weights were found, not downloaded.
test -z "$(find /opt/torch-home -newer "$start" -print -quit)"

# The task directory: the inputs, the converted points, an empty output/, one timestamp.
test -s "$base/input/scene/point_cloud_30000.ply"
test -s "$base/input/scene/sparse/0/points3D.ply"
test "$(ls "$base/input/scene/images" | wc -l)" = 225
test -d "$base/output" && test -w "$base/output" && test -z "$(ls -A "$base/output")"
test -z "$(find "$base" ! -user user -print -quit)"
test "$(find "$base" -printf '%T@\n' | sort -u)" = "1793059200.0000000000"
grep -q '"PSNR": 28.995' "$base/input/baseline_results.json"
rm -f "$start"
echo "smoke test passed"
