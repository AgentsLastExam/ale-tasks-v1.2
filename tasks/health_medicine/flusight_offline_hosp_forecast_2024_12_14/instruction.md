You are working on a Linux VM to produce a FluSight-style offline influenza hospitalization forecast.

Visible task files:
- `/home/user/flusight_offline_hosp_forecast_2024_12_14/base/input/task_prompt.md`
- `/home/user/flusight_offline_hosp_forecast_2024_12_14/base/input/output_contract.json`
- `/home/user/flusight_offline_hosp_forecast_2024_12_14/base/input/TASK_INSTRUCTIONS.md`
- `/home/user/flusight_offline_hosp_forecast_2024_12_14/base/input/forecast_output_schema.md`
- `/home/user/flusight_offline_hosp_forecast_2024_12_14/base/input/forecast_output_template.csv`
- `/home/user/flusight_offline_hosp_forecast_2024_12_14/base/input/historical_weekly_hospital_admissions_asof_2024-12-14.csv`
- `/home/user/flusight_offline_hosp_forecast_2024_12_14/base/input/locations.csv`
- `/home/user/flusight_offline_hosp_forecast_2024_12_14/base/input/source_provenance.md`
- `/home/user/flusight_offline_hosp_forecast_2024_12_14/base/input/runtime_env/pyproject.toml`
- `/home/user/flusight_offline_hosp_forecast_2024_12_14/base/input/runtime_env/uv.lock`
- `/home/user/flusight_offline_hosp_forecast_2024_12_14/base/software/bootstrap_runtime.sh`
- `/home/user/flusight_offline_hosp_forecast_2024_12_14/base/software/python_with_task_deps.sh`

What you must do:
1. Read `/home/user/flusight_offline_hosp_forecast_2024_12_14/base/input/task_prompt.md` and `/home/user/flusight_offline_hosp_forecast_2024_12_14/base/input/output_contract.json` first.
2. Use the archived historical snapshot in `/home/user/flusight_offline_hosp_forecast_2024_12_14/base/input/historical_weekly_hospital_admissions_asof_2024-12-14.csv` to forecast weekly admissions for the 53 required jurisdictions and four required target weeks.
3. Fill the staged template contract exactly and write one final file under `/home/user/flusight_offline_hosp_forecast_2024_12_14/base/output`:
   - `/home/user/flusight_offline_hosp_forecast_2024_12_14/base/output/submission.csv`
4. If you want the staged Python environment, materialize it with `/home/user/flusight_offline_hosp_forecast_2024_12_14/base/software/bootstrap_runtime.sh` and run Python with `/home/user/flusight_offline_hosp_forecast_2024_12_14/base/software/python_with_task_deps.sh`.

Rules:
- Do not use the internet or external files.
- Do not modify files under `/home/user/flusight_offline_hosp_forecast_2024_12_14/base/input`.
- Output must contain exactly 212 rows with the required columns and integer constraints.
- Write only the required `submission.csv` into the writable output directory.
