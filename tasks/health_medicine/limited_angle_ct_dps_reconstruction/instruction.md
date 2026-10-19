You are working on a Linux VM.

## Task Directory
`/home/user/limited_angle_ct_dps_reconstruction/base`

## Visible Inputs
- Limited-angle sinogram: `/home/user/limited_angle_ct_dps_reconstruction/base/input/sinogram.npy`
- Geometry spec: `/home/user/limited_angle_ct_dps_reconstruction/base/input/geometry.json`
- Diffusion model card: `/home/user/limited_angle_ct_dps_reconstruction/base/input/model_card.md`
- Pretrained checkpoint: `/home/user/limited_angle_ct_dps_reconstruction/base/input/ddpm_CT.pth`
- Detailed instructions: `/home/user/limited_angle_ct_dps_reconstruction/base/input/task_instructions.md`
- Optional runtime manifest: `/home/user/limited_angle_ct_dps_reconstruction/base/input/runtime_env/pyproject.toml` and `/home/user/limited_angle_ct_dps_reconstruction/base/input/runtime_env/uv.lock`

## Helper Scripts
- Runtime bootstrap: `/home/user/limited_angle_ct_dps_reconstruction/base/software/bootstrap_runtime.sh`
- Runtime Python entry point: `/home/user/limited_angle_ct_dps_reconstruction/base/software/python_with_runtime.sh`

## Your Task
Reconstruct a 512x512 attenuation image from the staged limited-angle fan-beam CT sinogram using Diffusion Posterior Sampling (DPS) or a compatible DPS-style method.

The intended workflow is:
1. Read `/home/user/limited_angle_ct_dps_reconstruction/base/input/task_instructions.md`, `model_card.md`, and `geometry.json`.
2. Build the task-local runtime once with `/home/user/limited_angle_ct_dps_reconstruction/base/software/bootstrap_runtime.sh`.
3. Use `/home/user/limited_angle_ct_dps_reconstruction/base/software/python_with_runtime.sh` for your Python runs after the bootstrap succeeds.
4. Load the limited-angle sinogram and configure the LEAP fan-beam geometry from `geometry.json`.
5. Load the DDPM checkpoint according to the architecture and scheduler in `model_card.md`.
6. Run a DPS-style reconstruction that combines the CT forward model with the diffusion prior.
7. Save only the final attenuation-domain reconstruction to:
   `/home/user/limited_angle_ct_dps_reconstruction/base/output/reconstruction.npy`

## Output Contract
- The file must be NumPy `.npy` data readable by `numpy.load`.
- The array must have shape `(512, 512)`.
- The array must be numeric and correspond to attenuation values in the original image domain.

## Evaluation Contract
Your reconstruction is judged by central-crop image quality.
The binary pass condition is:
- `PSNR >= 32.0 dB`
- `SSIM >= 0.90`
- both computed with `data_range = 0.04`

## Constraints
- Do not modify files under `/home/user/limited_angle_ct_dps_reconstruction/base/input`.
- Write your final answer only under `/home/user/limited_angle_ct_dps_reconstruction/base/output`.
- Do not use the internet or any external model weights beyond the staged checkpoint.
