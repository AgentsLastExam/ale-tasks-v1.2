# Limited-Angle CT Reconstruction With DPS

You are given a limited-angle fan-beam CT sinogram with 720 detector views over
a 90 degree acquisition arc. The measurements contain Poisson photon noise
(`i0 = 1e6` photons per detector bin before attenuation). Reconstruct the hidden
full-view attenuation image using Diffusion Posterior Sampling (DPS) or a
compatible DPS-style method.

## Required output

Write this file to `output/`:

- `reconstruction.npy` — a numeric `(512, 512)` NumPy array in attenuation units

## Suggested workflow

1. Inspect `geometry.json`, `model_card.md`, and `sinogram.npy`.
2. Configure the LEAP fan-beam geometry from `geometry.json`, using the
   `limited_angle` scenario: its angle array, detector convention and image
   orientation are given there.
3. Load the DDPM checkpoint from `ddpm_CT.pth` using the architecture and scheduler in `model_card.md`.
4. Reconstruct the image with DPS or a compatible method that combines the measurement likelihood and diffusion prior.
5. Save the final attenuation-domain reconstruction to `output/reconstruction.npy`.

## Evaluation

The reconstruction is compared with the hidden reference image on the central
480x480 crop (rows and columns 16 to 495), with `data_range = 0.04`:

- PSNR = 10 log10(0.04^2 / MSE) must be at least 24.5 dB.
- SSIM, as computed by `skimage.metrics.structural_similarity` with its defaults
  (7x7 uniform window, sample covariance, K1 = 0.01, K2 = 0.03) and
  `data_range = 0.04`, must be at least 0.84.

Both must hold. A missing, unreadable, wrongly shaped or non-finite array scores 0.

## Runtime notes

- `python` (Python 3.12) has PyTorch 2.11.0 (CPU), diffusers 0.37.1, NumPy 1.26.4,
  SciPy, scikit-image, Matplotlib and LEAP (`leapctype`, `leaptorch`, CPU build) installed.
- The machine has 16 CPUs, no GPU and no network access. `OMP_NUM_THREADS` is 16, so
  PyTorch uses 16 threads, and `OMP_WAIT_POLICY` is `PASSIVE`, so idle OpenMP threads do
  not spin. LEAP's CPU projector ignores `OMP_NUM_THREADS` and starts one thread per CPU
  the process may run on; when `nproc` reports more than 16, running LEAP under `taskset`
  with 16 CPUs avoids oversubscribing the limit.
- LEAP's TV functions and image filters (`TVgradient`, `TV_denoise`, `diffuse`, `BlurFilter`,
  `MedianFilter` and the rest) need its GPU build: in this CPU build they print
  `Error: GPU routines not included in this release!` and change nothing, so TV or filter
  regularizers in `RWLS` or `ASDPOCS` have no effect.
- Do not download external checkpoints or reference images.
