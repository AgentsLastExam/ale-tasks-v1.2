# Generator of this Task's reference data (build-time only)

Only the shared numerical and FITS helpers in `genlib.py` are used by the single-path check.
The original generators are kept here so the hidden visits and references can be rebuilt and
reviewed. Run from a directory holding a Python with the Task's eight packages:

1. `fit_visible.py`: joint fit of v1.1's visible visit (four exposures, point-sampled Gaussian
   PSF whose sigma grows 0.025 px per exposure, read noise only), started from a fitted
   catalog; writes `fits/visible_truth.json`. Its chi^2 weights carry a Poisson term the data do not have: data minus truth is 7.5-19.7 e- rms per exposure against 5.6 e- read noise.
2. `visible_truth.py`: the visible visit's truth file (`truth/acs_visit_f606w_lockman.json`);
   its twelve anchors agree with the fitted positions to 1e-4 px.
3. `gen_visits.py <out>`: the two hidden visits (`<out>/visits/`) and their truth files
   (`<out>/truth/`), deterministic (fixed seeds).
4. `make_reference.py <truth.json> <visit dir> <out>/ref`: each visit's five reference products.

`genlib.py` holds the shared forward model. The outputs are this Task's `tests/assets/`.
