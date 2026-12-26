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
- `ite_hat` must equal `mu1_hat - mu0_hat` for every row, within `1e-6 + 1e-5 * abs(mu1_hat - mu0_hat)`. No quantization is needed.

## Allowed methods

You may use any valid causal estimation approach that fits inside the guaranteed environment above. You are **not required** to reproduce the original TensorFlow 1.x GANITE implementation exactly. The paper context is GANITE; the required task is robust ITE estimation on IHDP using the guaranteed environment.

## Required artifacts

Write the following files under `output/artifacts/`. The evaluator deletes these paths before running the script. You may copy training diagnostics from a cache elsewhere in `output/`. Extra columns and files are allowed. Use nonblank labels, finite numbers and exact counts. Match labels as text across tables. Checked floating-point summaries allow `1e-6 + 1e-5 * abs(recomputed_value)` absolute error. All required files must be regular UTF-8 files (at most 64 MiB each).

### Candidate comparison

Use actual candidate measurements, not placeholders or losses constructed to match a target number. Held-out, fitted and proxy comparisons all qualify. Report what was measured, not what the final model might have achieved. Describe the fit and evaluation populations, configurations, and how the comparison informed or supported the choice in `run_notes.txt`.

- `model_selection.csv`: `candidate_id,method_name,measured_method,evaluation,objective,selection_objective,selected,valid_rows`. Compare at least two distinct candidates, one row per ID. Mark exactly one as selected; its `method_name` identifies the estimator used for inference. Repeat `method_name` exactly in `measured_method` if comparing the same configuration (ordinary refitting on more data is allowed). Otherwise name the proxy actually evaluated, e.g. a single model instead of an ensemble.
- `validation.csv`: `candidate_id,fold,replication,unit_id,used_for_fit,factual_hat`. Give each candidate's predicted factual outcome on the **same** evaluation rows of `train.csv`. Each candidate/fold/unit combination must be unique. Use any fold labels, including one common label for a single evaluation; repeated evaluations of the same unit use different labels. `valid_rows` counts these measurements per candidate. An optional `weight` must be positive and identical across candidates for each evaluation row (default 1).
- Set `used_for_fit` from whether this unit's outcome was used to fit or tune the predictor(s) producing this measurement, not in a subsequent refit. Both this flag and `selected` accept `true/false`, `yes/no`, `t/f`, `y/n` or `1/0`. Set `evaluation` per candidate to `held_out` if none of its flags are true, `fitted` if all are true, or `mixed` otherwise. For any proxy, fitted or mixed comparison include a `comparison_limit` on that summary row explaining the difference and what the error cannot establish. For example, a held-out proxy score is not a validation of the final ensemble; a fitted error is not out-of-sample performance. The verifier checks these declarations for consistency, not proof of how models were fitted. Do not mislabel comparisons in either the tables or notes.
- Use a common `objective`: `mse`, `rmse` or `mae` for the pooled (optionally weighted) mean squared error, its square root, or mean absolute error against `y_factual`. Prefix any with `mean_fold_` to compute the metric within each `fold`, then average folds equally. Give replication-specific folds distinct labels if they should be averaged separately. `selection_objective` is this checkable comparison value, not a prescribed training loss. Choose your own evaluation design, selection criterion and tie break. If using another criterion, report it alongside the comparison and explain your choice; include a nonblank `selection_reason` on the selected row if it does not minimize the reported comparison within tolerance.
- Alternatively, for a direct effect comparison, use `r_loss` or `mean_fold_r_loss` and replace `factual_hat` by `effect_hat,outcome_mean,propensity`. The squared residual is `(y_factual - outcome_mean - (treatment - propensity) * effect_hat)^2`. Use common nuisance estimates for each evaluation row, with propensity in `[0, 1]`. The same weighting and averaging rules apply.

### Overlap

- `overlap_units.csv`: `replication,unit_id,bin_id,propensity`. Include every training key exactly once, with its estimated probability of treatment in `[0, 1]` and assigned bin. Choose your own propensity model and binning.
- `overlap_diagnostics.csv`: `replication,bin_id,propensity_mean,n_treated,n_control`. At least five unique bins per replication (1–100). Report the arithmetic mean and actual training arm counts in each bin. Empty bins have zero counts and may use any placeholder mean in `[0, 1]`.
- Optional rows labeled `pooled` in `replication` may summarize individual bins across replications or the whole training population. Use a reported `bin_id` for a bin's pooled summary, or `all` for the grand total (unless `all` is itself a reported bin). For compatibility, a single row with any nonblank label is also accepted as a grand total when all its values match the total. Otherwise a known bin label identifies that bin, and a lone other label identifies the total. Pool the **units**, not the means of unequally sized bins or replications. Counts must be exact and means use the same tolerance as required summaries; empty bins follow the same convention. Optional bin summaries may cover a subset of bins, and may accompany the grand total. Do not repeat a bin's summary or the grand total.
- Required per-replication bins and per-unit evidence are checked independently of these optional rows. `diagnostics.overlap.pooled` reports the fraction of correct count/mean fields and per-row checks; absent pooled rows have no accuracy score. Malformed, duplicate or inconsistent optional rows produce `artifact_warnings`, not lost prediction credit. They cannot compensate for missing or incorrect required analyses. `artifacts_valid` refers to the required artifacts only.

### Heterogeneity

- `subgroup_ite.csv`: `subgroup_name,subgroup_value,n,mean_ite_hat,std_ite_hat`. Use at least two distinct names and genuinely different member sets. Report each name/value pair once, with its positive count, arithmetic mean and nonnegative population or sample standard deviation (0 for a singleton) of `ite_hat` in **this invocation's** `output.csv`.
- Names `x1` through `x25` mean exact numeric covariate levels in the supplied test, joined by key. For all other names (including ranges, intersections or an overall group), declare the membership in `subgroup_members.csv`: `subgroup_name,subgroup_value,replication,unit_id`. Include only custom groups, one row per test unit per group. Groups can overlap or cover subsets. This file is unnecessary for exact levels alone.

### Notes

`run_notes.txt` (at least 100 characters after trimming): explain the method, validation design and choice, overlap assessment and subgroup definitions. Distinguish cached work, proxies and refits where applicable. Exact keywords are not required. Topic cues are reported for review, not used as a substitute for the numerical checks.

## Official score

The official Layer 1 score is **mean `sqrt(epsilon_PEHE)` across the 100 IHDP replications**: compute ITE RMSE within each replication, then average. Lower is better. The prediction score is `1 - S / 2.80` clamped to `[0, 1]`, with the mean error `S` rounded to nine decimals. Valid predictions earn 60% of the prediction score. The remaining shares of that score depend independently on a valid model comparison (15%), overlap analysis (10%), subgroup analysis (10%) and run notes (5%). Missing or inconsistent supporting evidence loses only its share. Optional pooled rows are diagnostic only. An invalid prediction file earns zero. Orbit rounds the final reward to three decimals.
