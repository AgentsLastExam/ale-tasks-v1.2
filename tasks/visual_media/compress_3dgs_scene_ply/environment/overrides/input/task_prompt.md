You are on a Linux machine with an NVIDIA GPU for a 3D Gaussian Splatting scene-compression task.

Goal:
- compress `input/scene/point_cloud_30000.ply` (1,268,790 Gaussians)
- render the LLFF holdout views from your compressed model
- write the required output files under `output/`

Visible files:
- `input/baseline_results.json`
- `input/scene/point_cloud_30000.ply`
- `input/scene/sparse/0/` (with `points3D.ply`, the COLMAP points converted as the official loader converts them on first load)
- `input/scene/images/`
- `input/scene_manifest.json`

Important visibility rule:
- The filenames for the holdout views are public and listed in `input/scene_manifest.json`: every 8th image of the sorted names, the official loader's `--eval` split.
- The JPG files for those holdout names under visible `input/scene/images/` are placeholders only. The real holdout photos are hidden and used only for grading.

What to produce:
- `output/point_cloud_30000_compressed.ply`
- `output/rendered_test_views/<holdout filename>` for every holdout filename in the manifest, named exactly as listed there (for example `output/rendered_test_views/DSC05572.jpg`)
- `output/results.json`
- `output/compression_report.json`

`point_cloud_30000_compressed.ply` must be a Gaussian model the official runtime loads (`GaussianModel(3).load_ply`): its first element holds one record per Gaussian with the properties `x`, `y`, `z`, `f_dc_0`..`f_dc_2`, `f_rest_0`..`f_rest_44` (SH degree 3), `opacity`, `scale_0`..`scale_2` and `rot_0`..`rot_3` (`nx`, `ny`, `nz` may be present). The number of Gaussians is the number of records in the file.

Each rendered test view must be the official renderer's image of your compressed model at that holdout camera, at the camera's full resolution of 1264x832 with a black background (`render.py`'s defaults), saved as JPEG at quality 75 or higher.

Required output schemas:

`results.json` must contain:
```json
{
  "ours_30000": {
    "gaussian_count": <int, must equal the compressed PLY's number of Gaussians>
  }
}
```

`compression_report.json` must contain:
```json
{
  "gaussian_count_before": <int, must equal original count 1268790>,
  "gaussian_count_after": <int, must equal the compressed PLY's number of Gaussians>
}
```

Other keys may be added to either file.

Required pass conditions:
- gaussian-count reduction >= 80%: at most 253,758 Gaussians
- average PSNR >= baseline PSNR - 2.0 dB
- average SSIM >= baseline SSIM * 0.92

How the pass conditions are measured: the grader loads your compressed PLY with the official loader and renders the 29 holdout views itself, at 1264x832 with a black background, quantized to 8-bit as `render.py` saves its PNGs. PSNR and SSIM are computed in RGB against the hidden holdout photos with the functions `metrics.py` uses (`utils.image_utils.psnr`, `utils.loss_utils.ssim`) and averaged over the 29 views. `input/baseline_results.json` holds the uncompressed model's values under this same protocol, so the floors are 26.9957 dB and 0.81816. Each of your rendered test views must also match the grader's render of the same view to within JPEG compression: a PSNR of at least 33 dB between the two images, for every view (JPEG quality 75 of the official render gives 35.5 dB or more on this scene).

Use the official `graphdeco-inria/gaussian-splatting` renderer/runtime at commit
`472689c0dc70417448fb451bf529ae532d32c095` installed under `/opt/gaussian-splatting`, through the
entry points in `software/` (see `software/README.md`).
