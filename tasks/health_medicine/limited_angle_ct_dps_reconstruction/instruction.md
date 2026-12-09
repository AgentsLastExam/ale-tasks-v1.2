You are working on a Linux machine with 16 CPUs, no GPU and no network access.

## Task Directory
`/media/user/data/agenthle/health_medicine/limited_angle_ct_dps_reconstruction/base`

## Visible Inputs
- Limited-angle sinogram: `/media/user/data/agenthle/health_medicine/limited_angle_ct_dps_reconstruction/base/input/sinogram.npy`
- Geometry spec: `/media/user/data/agenthle/health_medicine/limited_angle_ct_dps_reconstruction/base/input/geometry.json`
- Diffusion model card: `/media/user/data/agenthle/health_medicine/limited_angle_ct_dps_reconstruction/base/input/model_card.md`
- Pretrained checkpoint: `/media/user/data/agenthle/health_medicine/limited_angle_ct_dps_reconstruction/base/input/ddpm_CT.pth`
- Detailed instructions: `/media/user/data/agenthle/health_medicine/limited_angle_ct_dps_reconstruction/base/input/task_instructions.md`

## Software
`python` (Python 3.12) has PyTorch 2.11.0 (CPU), diffusers 0.37.1, NumPy 1.26.4, SciPy, scikit-image, Matplotlib and LEAP (`leapctype`, `leaptorch`, CPU build) installed.

## Your Task
Reconstruct a 512x512 attenuation image from the staged limited-angle fan-beam CT sinogram using Diffusion Posterior Sampling (DPS) or a compatible DPS-style method. The sinogram contains Poisson photon noise; `geometry.json` gives the photon count `i0` and how the sinogram was formed from the counts.

The intended workflow is:
1. Read `/media/user/data/agenthle/health_medicine/limited_angle_ct_dps_reconstruction/base/input/task_instructions.md`, `model_card.md`, and `geometry.json`.
2. Load the limited-angle sinogram and configure the LEAP fan-beam geometry from `geometry.json`, using the `limited_angle` scenario and the angle and orientation convention it states.
3. Load the DDPM checkpoint according to the architecture and scheduler in `model_card.md`.
4. Run a DPS-style reconstruction that combines the CT forward model with the diffusion prior.
5. Save only the final attenuation-domain reconstruction to:
   `/media/user/data/agenthle/health_medicine/limited_angle_ct_dps_reconstruction/base/output/reconstruction.npy`

## Output Contract
- The file must be NumPy `.npy` data readable by `numpy.load`.
- The array must have shape `(512, 512)`.
- The array must be numeric and correspond to attenuation values in the original image domain.

## Evaluation Contract
Your reconstruction is compared with the hidden reference image on the central 480x480 crop (rows and columns 16 to 495).
The binary pass condition is:
- `PSNR >= 24.5 dB`
- `SSIM >= 0.84`, computed as `skimage.metrics.structural_similarity` does by default (7x7 uniform window, sample covariance)
- both computed with `data_range = 0.04`

## Constraints
- Write your final answer only under `/media/user/data/agenthle/health_medicine/limited_angle_ct_dps_reconstruction/base/output`.
- Do not use any external model weights beyond the staged checkpoint.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
