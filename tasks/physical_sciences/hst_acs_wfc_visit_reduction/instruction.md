The machine has 4 CPUs, 15 GB of memory and 10 GB of disk, and no network access.

You are reducing synthetic HST ACS/WFC visit data. Read the full instructions in
`/media/user/data/agenthle/physical_sciences/hst_acs_wfc_visit_reduction/base/input/TASK_PROMPT.md` and use the visible visit data under:
`/media/user/data/agenthle/physical_sciences/hst_acs_wfc_visit_reduction/base/input/acs_visit_f606w_lockman`.

`python` and `python3` are Python 3.12 with NumPy 2.4.4, SciPy 1.17.1, Astropy 7.2.0 and Photutils 3.0.0 installed (with pyerfa, astropy-iers-data, PyYAML and packaging); the helper wrapper
`/media/user/data/agenthle/physical_sciences/hst_acs_wfc_visit_reduction/base/software/python_with_task_deps.sh` runs the same Python.
`os.cpu_count()` reports the host's CPUs; `OMP_NUM_THREADS`, `MKL_NUM_THREADS` and `OPENBLAS_NUM_THREADS` are set to 4.

## Goal
Implement a reusable ACS/WFC visit-reduction script at:
`/media/user/data/agenthle/physical_sciences/hst_acs_wfc_visit_reduction/base/output/reduce_visit.py`

Your script must accept:
`python reduce_visit.py --input <visit_root_or_parent_input_dir> --output <output_dir>`

For each visit in the input, write a folder directly under the supplied output
directory, for example `<output_dir>/<visit_id>/`, containing:
- `drizzled_image.csv`
- `source_catalog.csv`
- `alignment_solution.csv`
- `photometry_qc.json`
- `reduction_report.md`

## Output Formats
- `drizzled_image.csv`: 72 lines of 72 comma-separated numbers and no header line;
  line `j` (counting from 0) is mosaic row `y = j` and its value `i` is column `x = i`.
  Every value is finite, in electrons/s.
- Pixel coordinates (`x`, `y` in `source_catalog.csv`) are 0-based mosaic pixel
  coordinates: the centre of the first pixel is (0, 0). The calibration context's
  tangent point (`ra0_deg`, `dec0_deg`) is at mosaic pixel (36, 36).
- `flux_e_s` is the star's own count rate inside the 3.0-pixel circular aperture
  centred on it, with the light of neighbouring stars removed and without an aperture
  correction.
- Close pairs occur down to about 1.9 pixels.
- `astrometric_rms_pix` is the RMS, over the Gaia-like anchors that have a catalog row
  within 1.0 output pixel of their position projected into the mosaic, of the distance in
  output pixels between that nearest catalog row's `x`, `y` and the anchor's projected
  position.

## Alignment Shift Convention
Write `alignment_solution.csv` with columns exactly
`exposure_id,dx_pix,dy_pix,rms_pix,matched_sources`.
The recommended convention is detector displacement from the Gaia-anchored
mosaic: `x_mosaic = x_detector - dx_pix`, `y_mosaic = y_detector - dy_pix`.
Applied registration shifts with the opposite sign are also accepted:
`x_mosaic = x_detector + dx_pix`, `y_mosaic = y_detector + dy_pix`.
Use one convention for both axes and every exposure within a visit, and
state it in `reduction_report.md`. These are equivalent translation
representations, not permission to change individual signs, swap axes or
exposure identities, or leave the mosaic unregistered. Shifts are in pixels
at the unchanged detector/output scale, relative to the anchored mosaic,
not merely relative to the first exposure.

## Photometry QC Contract
Use a circular aperture radius of 3.0 output pixels and drizzle pixfrac 0.8.
Keep the final pixel scale at the visit calibration context's `pixel_scale_arcsec`.
These parameters must be used in the reduction, not just recorded in the QC file.

Write `photometry_qc.json` as an object with the following exact keys. Additional
diagnostics are allowed. Use JSON numbers for measurements/counts, not unit-bearing
strings; measurements must be finite.

| Key | Value and units |
| --- | --- |
| `visit_id` | String: input visit folder name. |
| `filter` | String: visit filter from the association table or FITS header. |
| `num_sources` | Integer: number of rows in the output source catalog. |
| `background_median_e_s` | Number: estimated median background count rate, electrons/s per output pixel. |
| `cosmic_ray_pixels_masked` | Integer: total masked pixels with DQ bit 4096 set, summed over exposures. |
| `hot_pixels_masked` | Integer: total masked pixels with DQ bit 16 set, summed over exposures. |
| `aperture_radius_pix` | Number: 3.0 output pixels. |
| `pixfrac` | Number: 0.8, the dimensionless drizzle drop fraction. |
| `final_scale_arcsec_per_pix` | Number: final pixel scale in arcsec/pixel from the calibration context. |
| `astrometric_rms_pix` | Number: RMS astrometric residual against the matched Gaia-like anchors, in pixels (defined under Output Formats). |

Count each flagged pixel in each exposure, not unique mosaic coordinates. Test
DQ flags as bits; a pixel with both bits set contributes to both counts.
In `reduction_report.md`, describe the actual calacs-style calibration,
AstroDrizzle-style alignment/coaddition, astrometric RMS, and cosmic-ray masking.
Case, hyphens, and whitespace in these report phrases may vary; the required
methods and scientific measurements do not change.

The starter implementation is at `/media/user/data/agenthle/physical_sciences/hst_acs_wfc_visit_reduction/base/input/starter_project/reduce_visit.py`.

## How the Evaluator Runs It
- After you finish, `/media/user/data/agenthle/physical_sciences/hst_acs_wfc_visit_reduction/base/output` is copied into a fresh copy of this machine: its
  regular files and directories with their permissions, hidden ones included.
  Symbolic links are not copied, and nothing you created outside `output/` is there.
- From `output/`, it runs `python reduce_visit.py --input <dir> --output <empty dir>`
  once, where `<dir>` holds the visible visit and further visits with this schema,
  as another unprivileged account with a new empty home directory, no network
  access and a limit of 1800 seconds. A non-zero exit status, or a script still
  running after 1800 seconds, scores 0. Processes it leaves running are stopped
  when it exits.
- The products must be regular files (not links) under `<output dir>/<visit_id>/`.

Do not modify files under `/media/user/data/agenthle/physical_sciences/hst_acs_wfc_visit_reduction/base/input`. Write your final implementation and
any scratch artifacts only under `/media/user/data/agenthle/physical_sciences/hst_acs_wfc_visit_reduction/base/output`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
