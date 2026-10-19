You are reducing synthetic HST ACS/WFC visit data on a Linux VM. Read the full
instructions in `/home/user/hst_acs_wfc_visit_reduction/base/input/TASK_PROMPT.md` and use the visible visit data under:
`/home/user/hst_acs_wfc_visit_reduction/base/input/acs_visit_f606w_lockman`.

## Goal
Implement a reusable ACS/WFC visit-reduction script at:
`/home/user/hst_acs_wfc_visit_reduction/base/output/reduce_visit.py`

Your script must accept:
`python reduce_visit.py --input <visit_root_or_parent_input_dir> --output <output_dir>`

For each visit in the input, write a folder directly under the supplied output
directory, for example `<output_dir>/<visit_id>/`, containing:
- `drizzled_image.csv`
- `source_catalog.csv`
- `alignment_solution.csv`
- `photometry_qc.json`
- `reduction_report.md`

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
| `astrometric_rms_pix` | Number: RMS astrometric residual against the matched Gaia-like anchors, in pixels. |

Count each flagged pixel in each exposure, not unique mosaic coordinates. Test
DQ flags as bits; a pixel with both bits set contributes to both counts.
In `reduction_report.md`, describe the actual calacs-style calibration,
AstroDrizzle-style alignment/coaddition, astrometric RMS, and cosmic-ray masking.
Case, hyphens, and whitespace in these report phrases may vary; the required
methods and scientific measurements do not change.

The starter implementation is at `/home/user/hst_acs_wfc_visit_reduction/base/input/starter_project/reduce_visit.py`. The runtime manifest is
under `/home/user/hst_acs_wfc_visit_reduction/base/input/runtime_env`, and the helper wrapper is:
`/home/user/hst_acs_wfc_visit_reduction/base/software/python_with_task_deps.sh`

Do not modify files under `/home/user/hst_acs_wfc_visit_reduction/base/input`. Write your final implementation and
any scratch artifacts only under `/home/user/hst_acs_wfc_visit_reduction/base/output`.
