You are working on a Linux machine with 4 CPUs, no GPU and no network access.

## Your Task

Calibrate the CT geometry parameters for a Catphan phantom reconstruction.

The input directory contains:
- `sinogram.npy` — measured sinogram (fan-beam CT, float32)
- `reference_image.npy` — ground-truth reconstructed image (512x512, float32)
- `reconstruct.py` — FBP reconstruction script using LEAP/leaptorch with nominal (slightly wrong) geometry parameters (SAD=800, SDD=1200, offset=0)

Your goal is to find the correct geometry parameters (SAD, SDD, detector offset,
and any other relevant geometric parameters) so that the reconstructed image
matches the reference image.

## Steps

1. Inspect `reconstruct.py` to understand the current geometry parameters and
   the LEAP-based FBP reconstruction pipeline.
2. Run the initial reconstruction with nominal parameters and compare against
   `reference_image.npy` to establish a baseline error, for example:
   `python /media/user/data/agenthle/health_medicine/ct_geometry_calibration_catphan/instance_1/input/reconstruct.py /media/user/data/agenthle/health_medicine/ct_geometry_calibration_catphan/instance_1/input/sinogram.npy --output /tmp/nominal_recon.npy`
3. Iteratively adjust the geometry parameters, run reconstructions, and compare
   outputs to `reference_image.npy` using SSIM and MSE metrics.
4. Continue optimization (e.g., using scipy.optimize.minimize or
   differential_evolution) until the reconstructed image achieves
   SSIM >= 0.95 and unnormalized MSE <= 4e-6 relative to `reference_image.npy`.
5. Save the final calibrated parameters to
   `/media/user/data/agenthle/health_medicine/ct_geometry_calibration_catphan/instance_1/output/geometry_calibrated.json`
   in the format below, and the final reconstructed image to
   `/media/user/data/agenthle/health_medicine/ct_geometry_calibration_catphan/instance_1/output/reconstructed_calibrated.npy`.

## Input Files
- Located at: `/media/user/data/agenthle/health_medicine/ct_geometry_calibration_catphan/instance_1/input`

## Output
- `/media/user/data/agenthle/health_medicine/ct_geometry_calibration_catphan/instance_1/output/geometry_calibrated.json` — calibrated parameters
- `/media/user/data/agenthle/health_medicine/ct_geometry_calibration_catphan/instance_1/output/reconstructed_calibrated.npy` — final reconstruction

Each file may be at most 16 MiB (16,777,216 bytes). Write the JSON as UTF-8 and the image
as a single `.npy` array of finite real numbers (integer or floating-point, no pickle).

## Geometry File Format

`geometry_calibrated.json` is a JSON object. These keys (case-sensitive) are read and must hold
finite JSON numbers (or, for `views` and `angles`, the forms below); any other key is ignored,
whatever it holds, so you may add notes or metrics, but a parameter stored under another name is
not applied.

| Key | Meaning | If absent |
|---|---|---|
| `SAD` | source-to-rotation-axis distance in mm (LEAP's `sod`); `0 < SAD < SDD <= 100000` | required |
| `SDD` | source-to-detector distance in mm (LEAP's `sdd`) | required |
| `DU` | detector column pitch in mm (LEAP's `pixelWidth`); `0 < DU <= 100` | `1.0` |
| `offset` | detector offset in mm, as in `reconstruct.py`: `centerCol = 0.5*(1024-1) + offset/DU` | `0.0` |
| `centerCol` | LEAP's `centerCol` directly, instead of `offset`; if both are given they must agree to within 1e-6 | from `offset` |
| `tau` | LEAP's center-of-rotation offset `tau` in mm | `0.0` |
| `offsetX`, `offsetY` | LEAP's volume offsets in mm (`set_volume`) | `0.0` |
| `views` | a list of 2–360 distinct integer row indices from 0–359, in the order used | all 360 rows in order (also if `null`) |
| `angles` | the projection angles in degrees (LEAP's `phis`) of the views used, replacing `reconstruct.py`'s: either a list with one number per view, or an object `{"start": a, "step": d, "count": n}` meaning `a + k*d` for `k = 0, ..., n-1`, computed in float64 | `reconstruct.py`'s angles of those rows: row `i` at `-i` degrees |

The effective `centerCol`, whether supplied or derived, must be within ±100000 columns.
Each of `tau`, `offsetX` and `offsetY` must be within ±10000 mm. For regular angles, `count`
must be an integer equal to the number of selected views. Each angle, listed or computed,
must be within ±100000 degrees before conversion to float32. These are inclusive format
limits, not suggested search ranges. LEAP must accept the geometry and return a finite reconstruction.

Everything else is fixed as in `reconstruct.py`: a flat detector of 1024 columns with row pitch
0.8 mm and `centerRow` 0, and a 512x512x1 volume of 0.8 mm voxels. For example, the nominal
geometry of `reconstruct.py` is `{"SAD": 800.0, "SDD": 1200.0, "offset": 0.0}`.

## Evaluation

The evaluator reconstructs its own copy of `sinogram.npy` from your geometry file with the
pipeline of `reconstruct.py`:

```python
sino = np.load("sinogram.npy").astype(np.float32)[views]   # all 360 rows when views is absent
phis = np.ascontiguousarray(np.asarray(angles_in_degrees, dtype=np.float32))   # row i at -i degrees when angles is absent
proj = Projector(forward_project=True, use_static=False, use_gpu=False, gpu_device=None, batch_size=1)
proj.set_fanbeam(len(phis), 1, 1024, 0.8, DU, 0.0, centerCol, phis, SAD, SDD, tau)
proj.leapct.set_flatDetector()
proj.set_volume(512, 512, 1, 0.8, 0.8, offsetX, offsetY, 0.0)
recon = torch.clamp(proj.fbp(torch.from_numpy(np.ascontiguousarray(sino[None, :, None, :]))).detach(), min=0.0).numpy()[0, 0]
```

The task is complete when both hold:
1. That reconstruction achieves SSIM >= 0.95 and unnormalized MSE <= 4e-6 relative to
   `reference_image.npy`.
2. Your `reconstructed_calibrated.npy` is that reconstruction: a 512x512 numeric array
   (singleton axes, as in shape (1, 512, 512), are dropped) whose largest absolute difference
   from the evaluator's reconstruction is at most 2e-4. Write the parameters at the precision
   you reconstructed with (Python's `json.dump` keeps floats exact); rounded parameters give a
   different reconstruction.

Reward is 1 if both conditions hold and 0 otherwise. The evaluator reports the replay's
SSIM, MSE and largest absolute pixel error against the reference, separately from the
submitted array's largest absolute difference from the replay. For each threshold, a
nonnegative reported margin means it was met. The replay's largest error against the
reference is diagnostic only. The 2e-4 tolerance checks numerical agreement
with the replay, not how the array was produced. An exact match to the reference neither
waives the two conditions nor disqualifies a reconstruction.

## Software
- `python` is Python 3.12 with LEAP 1.26 (CPU build: `leaptorch`, `leapctype`), PyTorch 2.11.0 (CPU), NumPy, SciPy, scikit-image, imageio, Pillow and Matplotlib installed; g++ and binutils are available.
- LEAP 1.26's source code and documentation are in `/opt/LEAP-1.26` (read-only).

## Important Constraints
- Do not modify files under `/media/user/data/agenthle/health_medicine/ct_geometry_calibration_catphan/instance_1/input`
- SSIM is computed via `skimage.metrics.structural_similarity(ref, recon, data_range=ref.max() - ref.min())`
- Unnormalized MSE = mean((ref - recon)**2), computed in float64

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
