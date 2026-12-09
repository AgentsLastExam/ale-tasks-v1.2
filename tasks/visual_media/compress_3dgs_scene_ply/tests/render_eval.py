"""Render a 3DGS PLY at the 29 holdout poses with the official runtime and score it.

usage: render_eval.py <ply> <out_dir>

Run by verify.py in a child process of its own (a crash, a hang or a poisoned CUDA context then
ends only this process), with /opt/gaussian-splatting (graphdeco-inria/gaussian-splatting
472689c) on PYTHONPATH. The protocol is render.py's and metrics.py's at that commit:

- cameras: this verifier's copy of the COLMAP bundle (assets/sparse/0), read with the official
  readColmapCameras and loadCam at resolution 1, i.e. the cameras' own 1264x832; the holdout
  views are every 8th of the sorted image names, the loader's --eval split;
- model: GaussianModel(3).load_ply, the official loader, so the Gaussians are the records it
  reads; every parameter, and the activated scales, must be finite;
- render: gaussian_renderer.render with render.py's PipelineParams defaults and a black
  background, quantized to 8 bits exactly as render.py's torchvision.utils.save_image writes
  its PNGs (x * 255 + 0.5, clamped, truncated);
- metrics: metrics.py's utils.image_utils.psnr and utils.loss_utils.ssim on the RGB render and
  the hidden photo (assets/test_images, uint8 / 255), averaged over the views.

It writes <out_dir>/result.json ({"status": "ok", ...} or {"status": <failure>, "error": ...})
and the quantized renders as <out_dir>/<name>.npy (uint8, H x W x 3) for verify.py's
comparison with the agent's JPEGs. Exit status 0 means result.json was written; anything else
is reported by verify.py.
"""

import json
import math
import sys
import time
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
SPARSE = HERE / "assets" / "sparse" / "0"
TEST_IMAGES = HERE / "assets" / "test_images"
WIDTH, HEIGHT = 1264, 832
LLFF_HOLD = 8


def finish(out_dir: Path, result: dict) -> None:
    (out_dir / "result.json").write_text(json.dumps(result))
    sys.exit(0)


def main() -> None:
    ply_path, out_dir = Path(sys.argv[1]), Path(sys.argv[2])
    started = time.monotonic()

    import numpy as np
    import torch

    if not torch.cuda.is_available():
        # Not the model's fault: verify.py turns this into a verifier error.
        print("CUDA is not available", file=sys.stderr)
        sys.exit(3)

    from gaussian_renderer import render
    from scene.colmap_loader import read_extrinsics_binary, read_intrinsics_binary
    from scene.dataset_readers import readColmapCameras
    from scene.gaussian_model import GaussianModel
    from utils.camera_utils import loadCam
    from utils.image_utils import psnr
    from utils.loss_utils import ssim

    extrinsics = read_extrinsics_binary(str(SPARSE / "images.bin"))
    intrinsics = read_intrinsics_binary(str(SPARSE / "cameras.bin"))
    names = sorted(Path(e.name).stem for e in extrinsics.values())
    holdout = {name for index, name in enumerate(names) if index % LLFF_HOLD == 0}
    held = {key: e for key, e in extrinsics.items() if Path(e.name).stem in holdout}
    infos = sorted(
        readColmapCameras(
            cam_extrinsics=held, cam_intrinsics=intrinsics, images_folder=str(TEST_IMAGES)
        ),
        key=lambda info: info.image_name,
    )
    args = SimpleNamespace(resolution=1, data_device="cuda")
    cameras = [loadCam(args, index, info, 1.0) for index, info in enumerate(infos)]
    for camera in cameras:
        if (camera.image_width, camera.image_height) != (WIDTH, HEIGHT):
            raise RuntimeError(
                f"camera {camera.image_name} is {camera.image_width}x{camera.image_height}"
            )

    gaussians = GaussianModel(3)
    try:
        gaussians.load_ply(str(ply_path))
    except Exception as exc:  # the delivered file, not the verifier
        finish(out_dir, {"status": "load_error", "error": f"{type(exc).__name__}: {exc}"[:2000]})
    count = int(gaussians.get_xyz.shape[0])
    parameters = {
        "xyz": gaussians._xyz,
        "f_dc": gaussians._features_dc,
        "f_rest": gaussians._features_rest,
        "opacity": gaussians._opacity,
        "scale": gaussians._scaling,
        "rot": gaussians._rotation,
        "exp(scale)": gaussians.get_scaling,
    }
    bad = [name for name, tensor in parameters.items() if not bool(torch.isfinite(tensor).all())]
    if bad:
        finish(
            out_dir,
            {"status": "nonfinite", "count": count, "error": "non-finite " + ", ".join(bad)},
        )
    if gaussians._scaling.shape[1] != 3 or gaussians._rotation.shape[1] != 4:
        finish(
            out_dir,
            {
                "status": "layout",
                "count": count,
                "error": f"{gaussians._scaling.shape[1]} scale and "
                f"{gaussians._rotation.shape[1]} rot properties, where rendering needs 3 and 4",
            },
        )

    pipe = SimpleNamespace(convert_SHs_python=False, compute_cov3D_python=False, debug=False)
    background = torch.tensor([0, 0, 0], dtype=torch.float32, device="cuda")
    psnrs, ssims, view_names = [], [], []
    try:
        with torch.no_grad():
            for camera in cameras:
                image = render(camera, gaussians, pipe, background)["render"]
                if not bool(torch.isfinite(image).all()):
                    finish(
                        out_dir,
                        {
                            "status": "nonfinite_render",
                            "count": count,
                            "error": f"the render of {camera.image_name} has non-finite pixels",
                        },
                    )
                quantized = (
                    image.mul(255).add_(0.5).clamp_(0, 255).permute(1, 2, 0).to("cpu", torch.uint8)
                )
                np.save(out_dir / f"{camera.image_name}.npy", quantized.numpy())
                rendered = quantized.permute(2, 0, 1).float().div(255).unsqueeze(0).cuda()
                gt = camera.original_image[0:3, :, :].unsqueeze(0)
                psnrs.append(float(psnr(rendered, gt).item()))
                ssims.append(float(ssim(rendered, gt).item()))
                view_names.append(camera.image_name)
    except Exception as exc:  # out of memory or a rasterizer error on this model
        finish(
            out_dir,
            {
                "status": "render_error",
                "count": count,
                "error": f"{type(exc).__name__}: {exc}"[:2000],
            },
        )

    mean_psnr = math.fsum(psnrs) / len(psnrs)
    mean_ssim = math.fsum(ssims) / len(ssims)
    finish(
        out_dir,
        {
            "status": "ok",
            "count": count,
            "names": view_names,
            "psnr": psnrs,
            "ssim": ssims,
            "mean_psnr": mean_psnr,
            "mean_ssim": mean_ssim,
            "seconds": round(time.monotonic() - started, 1),
            "gpu": torch.cuda.get_device_name(0),
        },
    )


if __name__ == "__main__":
    main()
