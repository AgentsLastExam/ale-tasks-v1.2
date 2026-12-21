You are working on a Linux precision-health data-analysis task. The machine has 4 CPUs and 15 GB of memory and no network access.

Read the staged benchmark brief and output contract first:
- `/media/user/data/agenthle/health_medicine/nhanes_confounder_sensitivity_analysis/base/input/task_spec.txt`
- `/media/user/data/agenthle/health_medicine/nhanes_confounder_sensitivity_analysis/base/input/output_contract.json`

Visible task inputs:
- `/media/user/data/agenthle/health_medicine/nhanes_confounder_sensitivity_analysis/base/input/3.demographics_clean_cycle1.csv`
- `/media/user/data/agenthle/health_medicine/nhanes_confounder_sensitivity_analysis/base/input/7.questionnaire_clean_cycle1.csv`
- `/media/user/data/agenthle/health_medicine/nhanes_confounder_sensitivity_analysis/base/input/8.response_clean_cycle1.csv`
- `/media/user/data/agenthle/health_medicine/nhanes_confounder_sensitivity_analysis/base/input/5.medications_clean_cycle1.csv`
- `/media/user/data/agenthle/health_medicine/nhanes_confounder_sensitivity_analysis/base/input/codebooks/`: CDC's NHANES 1999-2000 codebooks for the survey components these tables come from

`python` and `python3` are Python 3.12 with the pinned Python environment installed (NumPy 2.1.3, pandas 2.2.3, SciPy 1.15.3, statsmodels 0.14.4, patsy 1.0.2). This wrapper runs the same Python:
- `/media/user/data/agenthle/health_medicine/nhanes_confounder_sensitivity_analysis/base/software/python_with_task_deps.sh`

`os.cpu_count()` reports the host's CPUs; `OMP_NUM_THREADS`, `MKL_NUM_THREADS` and `OPENBLAS_NUM_THREADS` are set to 4.

Your job is to rebuild the analytic cohort and export exactly these files under `/media/user/data/agenthle/health_medicine/nhanes_confounder_sensitivity_analysis/base/output`:
- `/media/user/data/agenthle/health_medicine/nhanes_confounder_sensitivity_analysis/base/output/hpyl_nsaid_subset.csv`
- `/media/user/data/agenthle/health_medicine/nhanes_confounder_sensitivity_analysis/base/output/sensitivity_summary.csv`

Write them as regular files: symbolic links are not followed.

Requirements:
1. Follow the exact cohort construction, variable derivations, and model definitions in `task_spec.txt`. For the cardiac term of `MM_count`, use the maximum of the observed indicators, the sole observed indicator if only one is known, and zero if neither is known. A missing non-cardiac term makes the count missing.
2. Use `output_contract.json` for the exact output filenames, column order, formulas, and metadata fields.
3. In every summary row, report the association for a one-unit increase in `MM_count`:
   - Fit the stated unweighted logistic model by unpenalized maximum likelihood, with an intercept and model-based (non-robust) covariance.
   - Let `beta` be the fitted `MM_count` coefficient and `SE` its standard error. `estimate` is the odds ratio `exp(beta)`, not the log-odds coefficient.
   - `ci_low` and `ci_high` are the 95% Wald confidence limits on the odds-ratio scale: `exp(beta - z * SE)` and `exp(beta + z * SE)`, where `z` is the 97.5th percentile of the standard normal distribution.
   - `p_value` is the two-sided normal Wald test of `beta = 0`: `2 * Phi(-abs(beta / SE))`, where `Phi` is the standard normal cumulative distribution function.
   - `n` is the model's participant count and `events` is its count of `ulcer = 1` participants.
   - Leave `or_change_pct_vs_modelA_subset` blank for both Model A rows. For Model B, use `100 * (OR_B / OR_A_subset - 1)`.
   - Set `sddsrvyr_values` to `1`. Use the standard metadata values at the end of `task_spec.txt` in every row to identify `LBXHP1`, its `log1p` transform, the participant-level case-insensitive RXDDRUG substring rule using the specified list, and the unweighted fit without survey weights, PSU, or strata.
   - Preserve numerical precision when exporting; do not round estimates, intervals, or p-values for display.
4. Write only the required task outputs under `/media/user/data/agenthle/health_medicine/nhanes_confounder_sensitivity_analysis/base/output`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
