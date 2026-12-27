# Climate Emulation For Held-Out SSP245

Build an end-to-end climate-emulation pipeline from the staged CMIP6-derived Zarr store.

## Visible Inputs

- `input/data.zarr/`
- `input/metadata.json`
- `input/Starter.md`
- `input/output_contract.json`
- `input/runtime_env/`
- `software/bootstrap_runtime.sh`
- `software/python_with_task_deps.sh`

## What You Must Do

1. Open the staged Zarr store with cftime-aware decoding.
2. Build training tensors from `ssp126`, `ssp370`, and `ssp585`.
3. Build test inputs from the last 120 months of `ssp245`.
4. Use `member_id = 0` for target tensors, broadcast scalar forcings to the spatial grid, and rename `latitude` / `longitude` to `y` / `x` for spatial inputs.
5. Fit normalization on the training split only. Follow `preprocessing` in `input/output_contract.json` for paired chronological rows, independent raw/z-score/min-max storage choices and required training-channel statistics in `processed/metadata.json`, even for raw exports. Internal transforms and shuffles need not match the archival format.
6. Train any benchmark-safe open-source model or baseline you want.
7. Write the required files under `output/` exactly as described by `input/output_contract.json`, with `processed/test_predictions.npy` finite and in physical units (`tas` in K, `pr` in mm/day, as in `data.zarr`).
8. For `submissions/kaggle_submission.csv`, use row order month -> variable -> `y` -> `x` and format each `ID` as `tXXX_variable_lat_lon` with latitude and longitude rounded to two decimals.

## Important Note

The staged visible `data.zarr` masks every `ssp245` target label (`tas`, `pr`), the held-out test window included, as `NaN`. Use the training split to learn a predictor; the test-window target labels are not supplied.

You may fit on other visible members of the training scenarios as well; export member 0 targets. All six files, correct array shapes and consistent preprocessing tensors and metadata are prerequisites for scoring. A present but incorrect CSV loses only its 5% share.
