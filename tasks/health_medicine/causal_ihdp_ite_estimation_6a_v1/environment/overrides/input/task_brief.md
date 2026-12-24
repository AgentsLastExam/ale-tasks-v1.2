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
- `output/artifacts/validation.csv`
- `output/artifacts/overlap_diagnostics.csv`
- `output/artifacts/overlap_units.csv`
- `output/artifacts/subgroup_ite.csv`
- `output/artifacts/subgroup_members.csv` for custom groups
- `output/artifacts/run_notes.txt`

`output/output.csv` must have exactly these columns:

`replication,unit_id,mu0_hat,mu1_hat,ite_hat`

and `ite_hat` must equal `mu1_hat - mu0_hat` row by row within `1e-6 + 1e-5 * abs(mu1_hat - mu0_hat)`.

Follow **Required artifacts** in `input/task_readme.md` for the exact schemas and checks. Support the candidate comparison with keyed measurements, partition the training observations into propensity bins, and summarize ITEs from the supplied test directory, not the dummy run. Explain all three analyses and the inference method in the notes (at least 100 characters; no literal keywords required).

Fitted and proxy comparisons qualify. Identify the method actually measured, distinguish fitted from held-out rows, and disclose any limits on interpreting the error for the final estimator.

Optional pooled overlap totals or per-bin summaries receive separate accuracy diagnostics and warnings, not an all-or-nothing gate. The required per-replication bins, training measurements and test summaries remain mandatory.

## Working rules

- You may add helper code under `output/` and call it from `predict.sh`.
- Do not modify files under `input/`.
- If you want the pinned task runtime, use:

```bash
software/python_with_task_deps.sh your_script.py
```

That wrapper runs the task's Python 3.12, which has the pinned packages of `input/runtime_env/requirements.txt` installed; `python` and `python3` are the same interpreter.
