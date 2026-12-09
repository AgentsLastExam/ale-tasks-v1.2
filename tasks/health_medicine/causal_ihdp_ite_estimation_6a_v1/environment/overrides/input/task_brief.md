# IHDP ITE Estimation

You are solving a Linux causal-inference benchmark.

## Goal

Build a reusable inference entrypoint at:

- `output/predict.sh`

The evaluator will run it from the task root like this after solve time:

```bash
bash output/predict.sh <hidden_test_dir> output/output.csv
```

During your own checks, you can use the dummy test:

```bash
bash output/predict.sh input/dummy_test output/output.csv
```

## Required inputs

- `input/task_readme.md`
- `input/feature_schema.json`
- `input/train.csv`
- `input/dummy_test/test.csv`
- `input/runtime_env/requirements.txt`

## Required outputs

When your `predict.sh` runs, it must create:

- `output/output.csv`
- `output/artifacts/model_selection.csv`
- `output/artifacts/overlap_diagnostics.csv`
- `output/artifacts/subgroup_ite.csv`
- `output/artifacts/run_notes.txt`

`output/output.csv` must have exactly these columns:

`replication,unit_id,mu0_hat,mu1_hat,ite_hat`

and `ite_hat` must equal `mu1_hat - mu0_hat` row by row.

Artifact requirements:

- `output/artifacts/model_selection.csv`
  - required columns: `candidate_id`, `method_name`, `selection_objective`, `selected`, `valid_rows`
  - at least 2 candidate rows
  - exactly 1 selected row
  - finite numeric `selection_objective`
  - positive `valid_rows`
- `output/artifacts/overlap_diagnostics.csv`
  - required columns: `replication`, `bin_id`, `propensity_mean`, `n_treated`, `n_control`
  - all 100 replications must appear
  - at least 5 bins per replication
  - `propensity_mean` must lie in `[0, 1]`
  - `n_treated` and `n_control` must be non-negative
- `output/artifacts/subgroup_ite.csv`
  - required columns: `subgroup_name`, `subgroup_value`, `n`, `mean_ite_hat`, `std_ite_hat`
  - at least 2 distinct `subgroup_name` values
  - positive `n`
  - finite numeric treatment-effect summaries
- `output/artifacts/run_notes.txt`
  - at least 100 characters
  - must mention `method`, `validation`, `overlap`, and `subgroup`

## Working rules

- You may add helper code under `output/` and call it from `predict.sh`.
- Do not modify files under `input/`.
- If you want the pinned task runtime, use:

```bash
software/python_with_task_deps.sh your_script.py
```

That wrapper runs the task's Python 3.12, which has the pinned packages of `input/runtime_env/requirements.txt` installed; `python` and `python3` are the same interpreter.
