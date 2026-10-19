You are a climate scientist building an end-to-end climate-emulation pipeline on Linux.

## Your Task

Build a climate-emulation pipeline from a staged CMIP6-derived Zarr store and predict the held-out SSP245 test window.

1. Bootstrap the Python runtime: `bash /home/user/climate_prediction/base/software/bootstrap_runtime.sh`
2. Open the staged Zarr store at `/home/user/climate_prediction/base/input/data.zarr/` with cftime-aware decoding.
3. Build training tensors from scenarios `ssp126`, `ssp370`, and `ssp585` across all months.
4. Build test inputs from the last 120 months of `ssp245`.
5. Use `member_id = 0` for target tensors.
6. Broadcast scalar forcings (`CO2`, `CH4`) to the `(48, 72)` spatial grid.
7. Rename `latitude`/`longitude` dimensions to `y`/`x` for spatial inputs.
8. Fit normalization on the training split only.
9. Train any benchmark-safe open-source model or baseline.
10. Write the required output files under `/home/user/climate_prediction/base/output/` exactly as described by `/home/user/climate_prediction/base/input/output_contract.json`.

## Input Files

- Zarr store: `/home/user/climate_prediction/base/input/data.zarr/`
- Metadata: `/home/user/climate_prediction/base/input/metadata.json`
- Output contract: `/home/user/climate_prediction/base/input/output_contract.json`
- Starter guide: `/home/user/climate_prediction/base/input/Starter.md`
- Runtime manifest: `/home/user/climate_prediction/base/input/runtime_env/`

## Runtime

- Bootstrap deps: `bash /home/user/climate_prediction/base/software/bootstrap_runtime.sh`
- Run Python with deps: `/home/user/climate_prediction/base/software/python_with_task_deps.sh your_script.py`

## Output

Save all required files under `/home/user/climate_prediction/base/output/`:
- `processed/train_inputs.npy`, `processed/train_outputs.npy`, `processed/test_inputs.npy`
- `processed/metadata.json`, `processed/test_predictions.npy`
- `submissions/kaggle_submission.csv`

The visible `data.zarr` intentionally masks the held-out `ssp245` test-window target labels (`tas`, `pr`) as NaN. Use the training split to learn a predictor.
