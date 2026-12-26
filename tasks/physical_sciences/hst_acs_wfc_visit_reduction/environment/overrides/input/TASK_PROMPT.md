# HST ACS/WFC Visit Reduction

You are acting as an HST imaging reduction scientist. Build a reproducible
ACS/WFC reduction package for the synthetic visit data provided under `input/`.

## Visible Inputs

- `input/TASK_PROMPT.md`: this task prompt.
- `input/starter_project/reduce_visit.py`: incomplete starter implementation.
- `input/starter_project/requirements.txt`: suggested Python package baseline.
- `input/acs_visit_f606w_lockman/`: the visible ACS/WFC synthetic visit.

Each visit folder contains:

- `visit_asn.csv`: exposure association table and nominal dither shifts.
- `exposures/*_flt.fits`: single-extension ACS-style FITS images.
- `dq/*_dq.csv`: data-quality masks; `4096` marks cosmic rays and `16` marks hot pixels.
- `calibration_reference/acs_reference_context.json`: calibration constants and DQ semantics.
- `reference_catalogs/gaia_seed.csv`: Gaia-like astrometric anchors.

## Your Task

Implement a reusable `reduce_visit.py` that can reduce any visit with this schema.
Write your final implementation to:

`output/reduce_visit.py`

The evaluator will run your script as:

`python reduce_visit.py --input <visit_root_or_parent_input_dir> --output <output_dir>`

For every visit folder, your script must create `<output_dir>/<visit_id>/` with:

- `drizzled_image.csv`: 72x72 count-rate mosaic.
- `source_catalog.csv`: columns exactly `source_id,x,y,ra_deg,dec_deg,flux_e_s,mag_ab,snr,sharpness,flags`.
- `alignment_solution.csv`: columns exactly `exposure_id,dx_pix,dy_pix,rms_pix,matched_sources`.
- `photometry_qc.json`: visit id, filter, source count, background, masked cosmic-ray and hot-pixel counts, aperture radius, pixfrac, final pixel scale, and astrometric RMS.
- `reduction_report.md`: concise methods report describing calacs-style calibration, AstroDrizzle-style alignment/coaddition, astrometric RMS, and cosmic-ray masking.

## Output Formats

- `drizzled_image.csv`: 72 lines of 72 comma-separated numbers and no header line;
  line `j` (counting from 0) is mosaic row `y = j` and its value `i` is column `x = i`.
  Every value is finite, in electrons/s. Retain the calibrated sky in the mosaic;
  remove it for stellar photometry. The visit sky need not be zero.
- `source_catalog.csv`: columns exactly
  `source_id,x,y,ra_deg,dec_deg,flux_e_s,mag_ab,snr,sharpness,flags`.
  Use one uniquely identified row per detected star, finite numeric measurements,
  and a flags field (an empty field may mean no flags). Report SNR and sharpness
  using estimators appropriate to your extraction.
- Pixel coordinates (`x`, `y` in `source_catalog.csv`) are 0-based mosaic pixel
  coordinates: the centre of the first pixel is (0, 0). The calibration context's
  tangent point (`ra0_deg`, `dec0_deg`) is at mosaic pixel (36, 36).
- `flux_e_s` is the star's own count rate inside the 3.0-pixel circular aperture
  centred on it, with the light of neighbouring stars removed and without an aperture
  correction.
- `mag_ab` uses the same positive aperture rate:
  `ab_zeropoint - 2.5 * log10(flux_e_s)` with this visit's zeropoint.
  Retain enough precision for the two columns to agree within 0.01 mag.
- Close pairs occur down to about 1.9 pixels. Recovery and photometry of
  individual companions matter, as do completeness beyond the supplied
  anchors and avoiding spurious or duplicate sources.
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
include the corresponding equation above (at least the x equation) in
`reduction_report.md` so the table is unambiguous. Use one row for each
exposure ID, with finite shifts, a finite nonnegative residual RMS in
pixels and a nonnegative integer match count. The two signs are equivalent translation
representations, not permission to change individual signs, swap axes or
exposure identities, or leave the mosaic unregistered. Shifts are in pixels
at the unchanged detector/output scale, relative to the anchored mosaic,
not merely relative to the first exposure.

## Photometry QC Contract
Use a circular aperture radius of 3.0 output pixels and drizzle pixfrac 0.8.
Keep the final pixel scale at the visit calibration context's `pixel_scale_arcsec`.
These parameters must be used in the reduction, not just recorded in the QC file.
Equivalent methods qualify when the calibrated mosaic, shifts, DQ response and
aperture rates support the stated operations. The alignment table, catalog and
QC provide intermediate evidence; no separate execution trace is required.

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
Explain how you corrected for bias, dark and the visit's flat, excluded or
repaired flagged pixels, registered the exposures and combined their count
rates (for example, describe the kernel and weighting). Give the anchor RMS in
pixels or refer to the value in the QC file. Descriptions and any quoted
measurements must agree with this visit's products; method names alone are
not descriptions. Equivalent wording is welcome. For the automated checks,
name each operation alongside the data it acts on. For example, label the
catalog residual as `Anchor RMS: <value> pix` or state that the anchor RMS
is in QC. Distinguish it from per-exposure or image residuals.

## How the Evaluator Runs It

- After you finish, `output/` is copied into a fresh copy of this machine: its
  regular files and directories with their permissions, hidden ones included.
  Symbolic links are not copied, and nothing you created outside `output/` is there.
- From `output/`, it runs `python reduce_visit.py --input <dir> --output <empty dir>`
  first on a parent directory, where `<dir>` holds the visible visit and further visits with this schema,
  as another unprivileged account with a new empty home directory, no network
  access and a limit of 1800 seconds. In this call a non-zero exit status or a script still
  running after 1800 seconds, scores 0. Processes it leaves running are stopped
  when it exits.
- A separate call uses a single visit folder of the same schema and another
  empty output directory, with a 660-second limit. Write the same five files.
  This check tests portability and the measured response to the visit's
  calibration, DQ flags, background, drizzle and aperture parameters. Failure
  here affects only part of the related credit, not the entire parent run.
  Square drops and Gaussian kernels with FWHM set by pixfrac, different
  weighting schemes and DQ repair are supported. Report what you actually use.
- Products must be regular files (not links), at most 16 MiB each, under
  `<output dir>/<visit_id>/`. Missing or unreadable products lose dependent
  credit; independently usable measurements still count.

Do not modify files under `input/`. Put solver-created files only under `output/`.
