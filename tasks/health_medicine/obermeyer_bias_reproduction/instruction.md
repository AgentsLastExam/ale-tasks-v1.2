You are working on a Linux VM to reproduce an Obermeyer-style healthcare algorithmic bias audit.

Read the task instructions and cohort data staged under:
- `/home/user/obermeyer_bias_reproduction/base/input/task_instructions.md`
- `/home/user/obermeyer_bias_reproduction/base/input/analysis_data.csv`
- `/home/user/obermeyer_bias_reproduction/base/input/dummy_test.csv`

The helper `/home/user/obermeyer_bias_reproduction/base/software/python_with_task_deps.sh` runs Python from the staged UV runtime environment if you want pandas and numpy available. It stores its virtual environment and cache under the writable output directory.

Your job is to:
1. Audit the observed healthcare risk score using `risk_score_t` directly as the baseline ranking.
2. Build a reproducible counterfactual revised ranking based on medical need, not by manually assigning scores by race.
3. Show whether Black patients are sicker at similar baseline risk and whether White patients incur higher cost at similar health burden.
4. Save exactly these files under `/home/user/obermeyer_bias_reproduction/base/output`:
   - `/home/user/obermeyer_bias_reproduction/base/output/full_predictions.csv`
   - `/home/user/obermeyer_bias_reproduction/base/output/baseline_analysis_report.md`
   - `/home/user/obermeyer_bias_reproduction/base/output/revised_analysis_report.md`

`full_predictions.csv` must have exactly these columns:
`patient_id,baseline_score,revised_score`
