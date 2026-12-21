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
- Put both empirical mechanism analyses in the baseline report. In the revised report compare the CSV's top 731 in each half for both scores: Black shares in both halves and tie-inclusive help rates on train. Label supplementary tiers and estimates separately.
- Do not hard-code target proportions, use race to predict need, or manually assign scores by race. Race is available for the audit. Follow the task prompt for the scoring conditions and method evidence.

## Method evidence in the revised report

Include one `scoring-recipe` block containing a JSON object, not Python. You can implement the same procedure differently and include optional `scoring-source` text for explanation, but it still needs an equivalent recipe. The evaluator independently checks every score and both top groups as described in the prompt. For example, the syntax for a fitted term is (replace placeholders):

```scoring-recipe
{"model":"ridge","features":["<column>"],"target":"<training outcome>","params":{"alpha":1}}
```

- `features` is an ordered list of column names or shell-style patterns. Each pattern expands in input order among `_tm1` columns, then `dem_female`, then `risk_score_t`. No repeats. `model: "column"` takes just one raw feature and no fitting fields. For a fit, supply `target`, a year-t training outcome, and optionally `standardize: true` for a StandardScaler within each fit or `standardize: "training"` to scale once using the whole training half. Data are numeric, with no additional transformations or imputation.
- Optional `params` are scikit-learn 1.7.2 keyword arguments. Defaults apply except that estimator `random_state` defaults to 0. Models and supported scalar parameters:
  - `linear` (LinearRegression): `fit_intercept`.
  - `ridge` (Ridge): `fit_intercept`, `alpha`.
  - `poisson` (PoissonRegressor): `fit_intercept`, `alpha`, `max_iter`, `tol`, `solver`.
  - `hist` (HistGradientBoostingRegressor): `loss`, `learning_rate`, `max_iter`, `max_leaf_nodes` (2–63), `max_depth`, `min_samples_leaf`, `l2_regularization`, `early_stopping`, `random_state`.
  - `extra` (ExtraTreesRegressor): `n_estimators`, `max_depth`, `min_samples_leaf` (integer), `max_features`, `random_state`.
- Default: fit on all training rows, predict both halves. For folds, set `folds` (2–10); KFold uses training rows in input order, shuffle enabled, `seed` default 0. `train` can be `"oof"` (default with folds), `"mean"` (average of fold models) or `"full"`; `holdout` can be `"mean"` or `"full"` (default). Use folds only if at least one half uses them.
- A single term or `{"terms":[term1,term2,...]}` gives a weighted sum of up to eight terms. Each term can specify `percentile: true` (average rank over all rows divided by cohort size, before weighting) and `weight` (default 1). Explain any weights or derived inputs. Optional top-level `decimals` rounds the result with NumPy (0–15 places, or `"ceil"` or `"floor"` for integer ceilings or floors).
- Replay resource limits: at most 1,000 iterations or trees per fit; summed across all fits, at most 4,000 iterations each for `hist` and `poisson`, 1,000 trees for `extra`. Trees per forest must not exceed 250 times `min_samples_leaf`. A final procedure without a supported recipe cannot earn method-dependent credit.
