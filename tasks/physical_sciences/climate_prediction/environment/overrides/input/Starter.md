# Climate Prediction Starter

Visible staged assets:

- `input/data.zarr/` — CMIP6-derived Zarr store with every `ssp245` `tas`/`pr` label, the held-out last 120 months included, masked out as `NaN`
- `input/metadata.json` — staged summary of variables, grid and split; compute training statistics for your export
- `input/output_contract.json` — benchmark output contract
- `software/bootstrap_runtime.sh`
- `software/python_with_task_deps.sh`

Modeling contract:

1. Open `data.zarr` with cftime-aware decoding.
2. Use training scenarios `ssp126`, `ssp370`, and `ssp585` across all months.
3. Treat the last 120 months of `ssp245` as the held-out prediction window.
4. Export `member_id = 0` targets. Other visible members of the training scenarios may also be used for model fitting.
5. Broadcast scalar forcings (`CO2`, `CH4`) to the `(48, 72)` grid.
6. Rename `latitude` / `longitude` dimensions to `y` / `x` for spatial inputs.
7. Fit normalization on the training concatenation only. Follow `preprocessing` in `output_contract.json` for paired chronological row orders, independent raw/z-score/min-max storage choices and required training-channel statistics in `processed/metadata.json`, including for raw exports. Undo any other model-internal transforms and shuffles before export.
8. Predict the hidden `ssp245` test window and emit the files described in `output_contract.json`, with `test_predictions.npy` finite and in physical units: `tas` in K and `pr` in mm/day, as in `data.zarr`.
9. Write `submissions/kaggle_submission.csv` with rows ordered by month, then variable, then `y`, then `x`.
10. Format each CSV `ID` as `tXXX_variable_lat_lon`, where month is zero-padded to three digits and lat/lon are rounded to two decimals, for example `t000_tas_-88.59_1.88`.

All six files, correct array shapes and consistent preprocessing tensors and metadata are prerequisites for scoring. A present but incorrect CSV loses only its 5% share.
