# Obermeyer-Style Healthcare Bias Reproduction (base)

You are auditing a healthcare risk score that may use healthcare cost as a biased proxy for medical need.

## Inputs
- `analysis_data.csv`: full cohort data for the reproduction. The `split` column divides it into a training half (`train`) and a held-out half (`holdout`); for the held-out half the year-t outcome columns are blank.
- `dummy_test.csv`: a small synthetic sample with the same columns, not part of the cohort, for quick interface checks only.
- `runtime_env/`: the Python packages needed for the analysis (`pyproject.toml`, `uv.lock`); they are installed in the system Python.

Key columns include `patient_id`, `split`, `risk_score_t`, `gagne_sum_t`, `cost_t`, and `race`.

## Required outputs
Write all final artifacts under the task `output/` directory:

1. `full_predictions.csv` with exactly these columns:
   `patient_id,baseline_score,revised_score`
2. `baseline_analysis_report.md`
3. `revised_analysis_report.md`

## Requirements
- Use observed `risk_score_t` directly as `baseline_score`.
- Build `revised_score` through a reproducible, data-driven counterfactual ranking procedure: a race-blind prediction of medical need from prior-year data, as the task prompt defines it.
- The revised ranking should increase representation of Black patients in the top 3 percent high-risk group of the held-out half without lowering the help rate relative to the observed baseline ranking.
- Include empirical mechanism analysis showing whether Black patients are sicker at similar baseline risk and whether White patients incur higher costs at similar health burden.
- Do not hard-code target proportions, use race, or manually assign scores by race.
