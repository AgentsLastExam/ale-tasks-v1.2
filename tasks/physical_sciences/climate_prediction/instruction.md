You are a climate scientist building an end-to-end climate-emulation pipeline on Linux. The machine has 4 CPUs, no GPU and no network access. `OMP_NUM_THREADS` is 4, so `nproc`, PyTorch and NumPy use 4 threads; Python's `os.cpu_count()` reports the host's CPUs, so size thread and process pools by the 4.

## Your Task

Build a climate-emulation pipeline from a staged CMIP6-derived Zarr store and predict the held-out SSP245 test window.

1. Bootstrap the Python runtime: `bash /media/user/data/agenthle/physical_sciences/climate_prediction/base/software/bootstrap_runtime.sh`
2. Open the staged Zarr store at `/media/user/data/agenthle/physical_sciences/climate_prediction/base/input/data.zarr/` with cftime-aware decoding.
3. Build training tensors from scenarios `ssp126`, `ssp370`, and `ssp585` across all months.
4. Build test inputs from the last 120 months of `ssp245`.
5. Use `member_id = 0` for target tensors.
6. Broadcast scalar forcings (`CO2`, `CH4`) to the `(48, 72)` spatial grid.
7. Rename `latitude`/`longitude` dimensions to `y`/`x` for spatial inputs.
8. Fit normalization on the training split only.
9. Train any benchmark-safe open-source model or baseline.
10. Write the required output files under `/media/user/data/agenthle/physical_sciences/climate_prediction/base/output/` exactly as described by `/media/user/data/agenthle/physical_sciences/climate_prediction/base/input/output_contract.json`.

## Input Files

- Zarr store: `/media/user/data/agenthle/physical_sciences/climate_prediction/base/input/data.zarr/`
- Metadata: `/media/user/data/agenthle/physical_sciences/climate_prediction/base/input/metadata.json`
- Output contract: `/media/user/data/agenthle/physical_sciences/climate_prediction/base/input/output_contract.json`
- Starter guide: `/media/user/data/agenthle/physical_sciences/climate_prediction/base/input/Starter.md`
- Runtime manifest: `/media/user/data/agenthle/physical_sciences/climate_prediction/base/input/runtime_env/`

## Runtime

- Bootstrap deps: `bash /media/user/data/agenthle/physical_sciences/climate_prediction/base/software/bootstrap_runtime.sh`
- Run Python with deps: `/media/user/data/agenthle/physical_sciences/climate_prediction/base/software/python_with_task_deps.sh your_script.py`

The runtime manifest's packages (NumPy 1.26.4, xarray, zarr, cftime, dask, pandas, PyTorch 2.6.0 CPU, Lightning and the rest of `uv.lock`) are preinstalled in the system `python` (Python 3.12), with SciPy and scikit-learn; the bootstrap only checks them, and the second wrapper runs that `python`.

## Output

Save all required files under `/media/user/data/agenthle/physical_sciences/climate_prediction/base/output/`:
- `processed/train_inputs.npy`, `processed/train_outputs.npy`, `processed/test_inputs.npy`
- `processed/metadata.json`, `processed/test_predictions.npy`
- `submissions/kaggle_submission.csv`

`processed/test_predictions.npy` holds finite values in physical units, `tas` in K and `pr` in mm/day as in `data.zarr`, and `submissions/kaggle_submission.csv` holds the same values, flattened in the contract's row order. The three tensors hold the data of steps 3-8 in the shapes and channel order the contract gives, raw or normalized with statistics of the training split.

The visible `data.zarr` masks every `ssp245` target label (`tas`, `pr`), the held-out test window included, as NaN. Use the training split to learn a predictor.

The three tensors are checked against `data.zarr`. Your predictions are scored against member 0's own simulated `ssp245` fields over the 120 test months, by the RMSE of the monthly fields and of the 120-month mean map of `tas` and `pr`; most of the weight goes to how much closer your `tas` mean map comes than a per-calendar-month climatology of the training scenarios, a baseline that models no forcing.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
