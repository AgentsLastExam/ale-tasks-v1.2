# Task Prompt

You are working offline in a Linux environment to forecast weekly influenza hospital admissions from a frozen FluSight historical snapshot.

Read these files first:

- `TASK_INSTRUCTIONS.md`
- `forecast_output_schema.md`
- `forecast_output_template.csv`
- `output_contract.json`

Use only the staged local files. Do not use the internet or any external data.

Your goal:

1. Use `historical_weekly_hospital_admissions_asof_2024-12-14.csv` to forecast weekly influenza hospital admissions for:
   - `US`
   - all 50 U.S. states
   - Washington, DC
   - Puerto Rico
2. Forecast the four target end dates:
   - `2024-12-21`
   - `2024-12-28`
   - `2025-01-04`
   - `2025-01-11`
3. Fill one row for every `(location, horizon)` pair in the staged template.
4. Write your final answer to `submission.csv` in the writable task output directory.

Required output columns:

- `reference_date`
- `location`
- `location_name`
- `horizon`
- `target_end_date`
- `point`
- `lower_95`
- `upper_95`

Output rules:

- Keep exactly the required 212 rows.
- `reference_date` must stay `2024-12-14`.
- `point`, `lower_95`, and `upper_95` must be non-negative integers.
- `lower_95 <= point <= upper_95`.

The task-local Python runtime is preinstalled: `python3` (Python 3.12) has numpy 2.2.6 and pandas 2.3.3, as pinned in `runtime_env/uv.lock`, and also scipy 1.15.3, statsmodels 0.14.6 and scikit-learn 1.7.2. Nothing needs to be installed:

- `../software/bootstrap_runtime.sh` only confirms this and exits.
- `../software/python_with_task_deps.sh` runs that same `python3` with your arguments.
