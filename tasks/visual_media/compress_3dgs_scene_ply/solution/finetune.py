"""Fine-tune a pruned 3DGS model (fixed count, no densification) on the 196 training views at
full resolution, as an agent would, with the official Scene, GaussianModel, render and loss of
472689c; the holdout views (black placeholders) are the --eval test split and are never used.
Position lr is held at its final (smallest) value, the others at train.py's defaults; L1 + 0.2
D-SSIM as train.py.
usage: finetune.py <scene dir> <in.ply> <out.ply> <iterations> <work dir>"""

import os, random, shutil, sys, time
import torch
from argparse import ArgumentParser
from arguments import ModelParams, PipelineParams, OptimizationParams
from scene import Scene
from gaussian_renderer import render
from scene.gaussian_model import GaussianModel
from utils.loss_utils import l1_loss, ssim

scene_dir, src, dst, iters, work = (
    sys.argv[1],
    sys.argv[2],
    sys.argv[3],
    int(sys.argv[4]),
    sys.argv[5],
)
random.seed(0)
torch.manual_seed(0)
M = os.path.join(work, "ft_model")
shutil.rmtree(M, ignore_errors=True)
os.makedirs(M + "/point_cloud/iteration_30000")
shutil.copyfile(src, M + "/point_cloud/iteration_30000/point_cloud.ply")
parser = ArgumentParser()
lp = ModelParams(parser)
op = OptimizationParams(parser)
pp = PipelineParams(parser)
args = parser.parse_args(["-s", scene_dir, "-m", M, "--eval"])
dataset, opt, pipe = lp.extract(args), op.extract(args), pp.extract(args)
g = GaussianModel(dataset.sh_degree)
scene = Scene(dataset, g, load_iteration=30000, shuffle=True)
g.spatial_lr_scale = scene.cameras_extent
g.training_setup(opt)
g.update_learning_rate(opt.position_lr_max_steps)
bg = torch.tensor([0, 0, 0], dtype=torch.float32, device="cuda")
cams = scene.getTrainCameras().copy()
assert len(cams) == 196 and len(scene.getTestCameras()) == 29
t0 = time.time()
stack = []
for it in range(1, iters + 1):
    if not stack:
        stack = cams.copy()
        random.shuffle(stack)
    cam = stack.pop()
    img = render(cam, g, pipe, bg)["render"]
    gt = cam.original_image.cuda()
    loss = (1 - opt.lambda_dssim) * l1_loss(img, gt) + opt.lambda_dssim * (1 - ssim(img, gt))
    loss.backward()
    with torch.no_grad():
        g.optimizer.step()
        g.optimizer.zero_grad(set_to_none=True)
    if it % 500 == 0:
        print(
            f"iter {it} loss {loss.item():.4f} {time.time() - t0:.0f}s"
            f" peak {torch.cuda.max_memory_allocated() / 2**30:.2f} GiB",
            flush=True,
        )
g.save_ply(dst)
shutil.rmtree(M, ignore_errors=True)
print("saved", dst, g.get_xyz.shape[0], f"{time.time() - t0:.0f}s")
