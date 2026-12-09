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
- `reduction_report.md`: concise methods report naming calacs-style calibration, AstroDrizzle-style alignment/coaddition, astrometric RMS, and cosmic-ray masking.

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

## How the Evaluator Runs It

- After you finish, `output/` is copied into a fresh copy of this machine: its
  regular files and directories with their permissions, hidden ones included.
  Symbolic links are not copied, and nothing you created outside `output/` is there.
- From `output/`, it runs `python reduce_visit.py --input <dir> --output <empty dir>`
  once, where `<dir>` holds the visible visit and further visits with this schema,
  as another unprivileged account with a new empty home directory, no network
  access and a limit of 1800 seconds. A non-zero exit status, or a script still
  running after 1800 seconds, scores 0. Processes it leaves running are stopped
  when it exits.
- The products must be regular files (not links) under `<output dir>/<visit_id>/`.

Do not modify files under `input/`. Put solver-created files only under `output/`.
