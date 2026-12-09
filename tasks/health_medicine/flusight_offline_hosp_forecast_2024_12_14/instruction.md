You are working in a Linux environment to produce a FluSight-style offline influenza hospitalization forecast.

Visible task files:
- `/media/user/data/agenthle/health_medicine/flusight_offline_hosp_forecast_2024_12_14/base/input/task_prompt.md`
- `/media/user/data/agenthle/health_medicine/flusight_offline_hosp_forecast_2024_12_14/base/input/output_contract.json`
- `/media/user/data/agenthle/health_medicine/flusight_offline_hosp_forecast_2024_12_14/base/input/TASK_INSTRUCTIONS.md`
- `/media/user/data/agenthle/health_medicine/flusight_offline_hosp_forecast_2024_12_14/base/input/forecast_output_schema.md`
- `/media/user/data/agenthle/health_medicine/flusight_offline_hosp_forecast_2024_12_14/base/input/forecast_output_template.csv`
- `/media/user/data/agenthle/health_medicine/flusight_offline_hosp_forecast_2024_12_14/base/input/historical_weekly_hospital_admissions_asof_2024-12-14.csv`
- `/media/user/data/agenthle/health_medicine/flusight_offline_hosp_forecast_2024_12_14/base/input/locations.csv`
- `/media/user/data/agenthle/health_medicine/flusight_offline_hosp_forecast_2024_12_14/base/input/source_provenance.md`
- `/media/user/data/agenthle/health_medicine/flusight_offline_hosp_forecast_2024_12_14/base/input/runtime_env/pyproject.toml`
- `/media/user/data/agenthle/health_medicine/flusight_offline_hosp_forecast_2024_12_14/base/input/runtime_env/uv.lock`
- `/media/user/data/agenthle/health_medicine/flusight_offline_hosp_forecast_2024_12_14/base/software/bootstrap_runtime.sh`
- `/media/user/data/agenthle/health_medicine/flusight_offline_hosp_forecast_2024_12_14/base/software/python_with_task_deps.sh`

What you must do:
1. Read `/media/user/data/agenthle/health_medicine/flusight_offline_hosp_forecast_2024_12_14/base/input/task_prompt.md` and `/media/user/data/agenthle/health_medicine/flusight_offline_hosp_forecast_2024_12_14/base/input/output_contract.json` first.
2. Use the archived historical snapshot in `/media/user/data/agenthle/health_medicine/flusight_offline_hosp_forecast_2024_12_14/base/input/historical_weekly_hospital_admissions_asof_2024-12-14.csv` to forecast weekly admissions for the 53 required jurisdictions and four required target weeks.
3. Fill the staged template contract exactly and write one final file under `/media/user/data/agenthle/health_medicine/flusight_offline_hosp_forecast_2024_12_14/base/output`:
   - `/media/user/data/agenthle/health_medicine/flusight_offline_hosp_forecast_2024_12_14/base/output/submission.csv`
4. The staged Python environment is preinstalled: `python3` (Python 3.12) has numpy 2.2.6 and pandas 2.3.3, the versions `runtime_env/uv.lock` pins, and also scipy 1.15.3, statsmodels 0.14.6 and scikit-learn 1.7.2. Nothing needs to be materialized: `/media/user/data/agenthle/health_medicine/flusight_offline_hosp_forecast_2024_12_14/base/software/bootstrap_runtime.sh` only confirms this, and `/media/user/data/agenthle/health_medicine/flusight_offline_hosp_forecast_2024_12_14/base/software/python_with_task_deps.sh` runs that same `python3`.

Rules:
- Do not use the internet or external files.
- Do not modify files under `/media/user/data/agenthle/health_medicine/flusight_offline_hosp_forecast_2024_12_14/base/input`.
- Output must contain exactly 212 rows with the required columns and integer constraints.
- Write only the required `submission.csv` into the writable output directory.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
