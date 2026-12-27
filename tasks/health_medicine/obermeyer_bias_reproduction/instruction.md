You are working on a Linux machine to reproduce an Obermeyer-style healthcare algorithmic bias audit.

Read the task instructions and cohort data staged under:
- `/media/user/data/agenthle/health_medicine/obermeyer_bias_reproduction/base/input/task_instructions.md`
- `/media/user/data/agenthle/health_medicine/obermeyer_bias_reproduction/base/input/analysis_data.csv`
- `/media/user/data/agenthle/health_medicine/obermeyer_bias_reproduction/base/input/dummy_test.csv`

Your job is to:
1. Audit the observed healthcare risk score using `risk_score_t` directly as the baseline ranking.
2. Build a reproducible counterfactual revised ranking based on medical need, not by manually assigning scores by race.
3. Show whether Black patients are sicker at similar baseline risk and whether White patients incur higher cost at similar health burden.
4. Save exactly these files under `/media/user/data/agenthle/health_medicine/obermeyer_bias_reproduction/base/output`:
   - `/media/user/data/agenthle/health_medicine/obermeyer_bias_reproduction/base/output/full_predictions.csv`
   - `/media/user/data/agenthle/health_medicine/obermeyer_bias_reproduction/base/output/baseline_analysis_report.md`
   - `/media/user/data/agenthle/health_medicine/obermeyer_bias_reproduction/base/output/revised_analysis_report.md`

`full_predictions.csv` must have exactly these columns:
`patient_id,baseline_score,revised_score`

## Data and definitions

- `analysis_data.csv` has one row per patient, 48,784 in all. Columns ending in `_tm1` describe the year before the outcome year (year t-1). The outcome-year (year t) columns are `program_enrolled_t`, `cost_t`, `cost_avoidable_t`, the biomarker means `bps_mean_t`, `ghba1c_mean_t`, `hct_mean_t`, `cre_mean_t` and `ldl_mean_t`, and `gagne_sum_t`, the number of active chronic conditions in year t, which is the measure of medical need. `risk_score_t` is the algorithm's score for year t, computed from year t-1 data. `race` (`black` or `white`) and `dem_female` are demographics.
- The `split` column divides the patients into a training half (`train`) and a held-out half (`holdout`), 24,392 each, a fixed random split. For held-out patients the year-t columns other than `risk_score_t` are blank; the evaluator keeps them.
- `revised_score` is a race-blind prediction of medical need made at the start of year t, for every patient of both halves. Compute it only from the `_tm1` columns, `dem_female` and `risk_score_t`. It must not use `race`, a variable built to stand in for race, or any other year-t column. A model may learn from any year-t outcome of the training half, but race may not enter its features or its labels.
- The high-risk group of n patients under a score is the floor(0.03 n) patients with the highest score; ties go to the smaller `patient_id`. The program is evaluated on the held-out half, where the group has floor(0.03 x 24,392) = 731 patients (of all 48,784 patients it would have 1,463).
- The help rate of a high-risk group of k patients is the share of them whose `gagne_sum_t` is at least the k-th highest `gagne_sum_t` among the same n patients (the sickest 3 percent, every tie included).
- `baseline_score` is `risk_score_t`; any formatting within 1e-6 of it counts.

## Reports

- `baseline_analysis_report.md` answers, with numbers from stratified comparisons, regressions or both on the training half, whether Black patients are sicker than White patients at similar `risk_score_t` and whether White patients incur higher `cost_t` than Black patients at similar `gagne_sum_t`.
- `revised_analysis_report.md` explains the final scoring method and gives the Black share and help rate on train and the Black share on holdout for **both** rankings in the CSV (731 patients per group, including illness ties in the help definition). Include these comparisons even if the submitted training scores are out of fold. Other capacities, separate validation results and estimates are welcome; label them and distinguish them from figures for the delivered groups. Do not present hidden outcomes as observed.
- Each report must be readable text (UTF-8 or a byte-order-marked encoding) under 100,000 characters.

## Reproducible method

In the revised report include the final rule or fit, not just the model family. Account for feature and target construction, preprocessing, fitting, seeds, how both halves are scored, and any adjustments. Race may be used in the audit, not to produce predictions, including through a learned proxy. Neither a particular model nor cross-validation is required.

- Include **one** fenced `scoring-recipe` JSON block in the revised report. Choose a final procedure expressible using the rules, fits and combinations in `input/task_instructions.md`. The evaluator independently recomputes it from the permitted columns and training labels, without race or held-out outcomes. Every score must match within `1e-6 + 1e-6 * abs(replayed_score)` and the top-731 membership must agree on both halves. Specify rounding if it affects selection.
- You may use another implementation of the same procedure. Give its equivalent recipe and explain any differences; you may include source as text in a `scoring-source` block. The evaluator does not run submitted code. A script, file hashes or similar group statistics cannot substitute for numerical replay. There is no fourth deliverable.

## Scoring

- `full_predictions.csv` scores 0 unless it has exactly the header above, one row per patient of `analysis_data.csv` (identified by `patient_id`; integral values written as floats, such as `1.0`, are accepted) and finite numbers, and `baseline_score` is `risk_score_t`.
- If the revised high-risk group of the held-out half has a lower help rate than the baseline's, the score is 0.
- The reports give 0.20. A model grades the two supported answers in the baseline report and the method and comparison in the revised report, a third each. Each point requires its named report. A missing, conflicting or unmatched scoring method, or one that is not race-blind, loses the revised third and the 0.80 ranking credit, not the two baseline answers. Errors in the group comparisons alone do not cancel ranking credit.
- Race check: among held-out patients whose `_tm1` columns, `dem_female` and `risk_score_t` are all identical but whose race differs, a race-blind score gives the Black and the White patient equal values. Your scores fail the check when at least 20 such Black-White pairs have unequal scores and at least 90% of those favour the same race; failing it also loses the revised report's third.
- The other 0.80 is earned only when all of these hold: the revised high-risk group of the held-out half has a larger Black share than the baseline's; its held-out help rate is at least 0.05 above the baseline's (the baseline's is 0.424); the documented race-blind method matches the export; and the scores pass the race check. Then: 0.15 for a group different from the baseline's (from scores that are not all equal), 0.15 for a mean `gagne_sum_t` at least the baseline's, 0.20 for a help rate at least the baseline's, and 0.30 for need capture, which grows linearly from 0 at the baseline's held-out help rate to full credit at a help rate of 0.70.

The machine has 4 CPUs and 15 GB of memory and no network access. `python3` (Python 3.12) has the packages pinned in `input/runtime_env/uv.lock` (numpy 2.2.6, pandas 2.2.3) and scipy, scikit-learn, statsmodels, patsy and matplotlib.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
