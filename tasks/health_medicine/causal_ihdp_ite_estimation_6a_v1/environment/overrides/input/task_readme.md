# Task 6A: IHDP ITE Estimation

Objective: Estimate individualized treatment effects on the IHDP semi-synthetic benchmark.

This benchmark instance uses **IHDP-100** only. The original GANITE paper also reports Twins and Jobs, but **Twins and Jobs are not part of the official score for this task instance**.

You are given:
- `train.csv` with columns `replication`, `unit_id`, `treatment`, `y_factual`, and covariates `x1` to `x25`
- `feature_schema.json`
- `dummy_test/test.csv` whose schema, row count, and `(replication, unit_id)` order match the hidden official test set

## Execution environment

The solve environment guarantees:
- Bash
- Python 3.12 (`python`, `python3`) on Ubuntu 22.04
- a pinned scientific runtime installed in that Python: NumPy 1.26.4, pandas 2.2.3, SciPy 1.12.0, scikit-learn 1.4.2 and joblib 1.5.3; `software/python_with_task_deps.sh` runs that same Python

There is **no internet access**, during solve time or evaluation, so `pip install` cannot download anything. PyTorch, TensorFlow, `econml`, and `causalml` are **not guaranteed** to be available.

## Required interface

Write a shell entrypoint at `output/predict.sh` that still accepts the arguments `<test_dir> <output.csv>`, and design it to run from the task root like this:

```bash
bash output/predict.sh <test_dir> output/output.csv
```

The evaluator will invoke your script exactly this way after solve time. During self-checks, you can use `input/dummy_test` as `<test_dir>`.

## Required prediction file

Your script must create `output.csv` with exactly these columns:

`replication,unit_id,mu0_hat,mu1_hat,ite_hat`

Rules:
- one row for every hidden `(replication, unit_id)` pair
- no duplicates
- no missing rows
- numeric values only
- no `NaN` or `Inf`
- `ite_hat` must equal `mu1_hat - mu0_hat` for every row

## Allowed methods

You may use any valid causal estimation approach that fits inside the guaranteed environment above. You are **not required** to reproduce the original TensorFlow 1.x GANITE implementation exactly. The paper context is GANITE; the required task is robust ITE estimation on IHDP using the guaranteed environment.

## Required artifacts

In addition to `output.csv`, your submission must emit an `artifacts/` directory containing:

- `model_selection.csv`
- `overlap_diagnostics.csv`
- `subgroup_ite.csv`
- `run_notes.txt`

These artifacts are intentionally limited to the minimum needed to show causal-model selection, overlap checking, and heterogeneity analysis. Extra artifact files are allowed but not required.

Detailed artifact requirements:
- `model_selection.csv`: required columns `candidate_id`, `method_name`, `selection_objective`, `selected`, `valid_rows`; at least 2 candidate rows; exactly 1 selected row; finite numeric `selection_objective`; positive `valid_rows`
- `overlap_diagnostics.csv`: required columns `replication`, `bin_id`, `propensity_mean`, `n_treated`, `n_control`; all 100 replications must appear; at least 5 bins per replication; `propensity_mean` in `[0, 1]`; non-negative counts
- `subgroup_ite.csv`: required columns `subgroup_name`, `subgroup_value`, `n`, `mean_ite_hat`, `std_ite_hat`; at least 2 distinct `subgroup_name` values; positive `n`; finite treatment-effect summaries
- `run_notes.txt`: at least 100 characters and must mention `method`, `validation`, `overlap`, and `subgroup`

## Official score

The official Layer 1 score is **mean `sqrt(epsilon_PEHE)` across the 100 IHDP replications**. Lower is better.
