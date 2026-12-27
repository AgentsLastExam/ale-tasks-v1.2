Estimate how the model's fixed-effect incidence ratio between mandate and control counties changes relative to day -14. Report the ratio at each requested day divided by the ratio at day -14, not the full mandate/control ratio. This comparison alone does not establish a causal effect.

Visible task files:
- `/media/user/data/agenthle/health_medicine/public_health_mask_mandate_ratio/base/input/task_prompt.md`
- `/media/user/data/agenthle/health_medicine/public_health_mask_mandate_ratio/base/input/output_schema.json`
- `/media/user/data/agenthle/health_medicine/public_health_mask_mandate_ratio/base/input/county_panel.csv`
- `/media/user/data/agenthle/health_medicine/public_health_mask_mandate_ratio/base/input/matched_pairs.csv`

R 4.5.3 with MASS, nlme, splines, dplyr and jsonlite is installed, and `Rscript` is on PATH.

What you must do:
1. Read the staged task prompt and output schema.
2. Build the stacked matched-pair county-day analysis frame and engineer the required lagged features.
3. Fit the specified log-link quasi-Poisson mixed model with the spline-by-treatment interaction by penalized quasi-likelihood. Any numerically equivalent implementation is acceptable if it preserves both the fitted contrasts and the covariance used for inference.
4. Compute the normalized ratios at relative days 14, 28, and 42, the arithmetic mean of the 42 daily normalized ratios over days 1..42, and the 95% confidence intervals at days 14, 28, and 42.
5. Write the results to `/media/user/data/agenthle/health_medicine/public_health_mask_mandate_ratio/base/output/results.json`.

Output rules:
- Write valid JSON only.
- Use exactly the nine keys listed in `output_schema.json`.
- Output numeric values, not strings.

Scoring: follow the specified analysis; only `results.json` is graded. The score measures numerical agreement, not how the model was fitted. The key set and both counts must be exact. The score is then the share of the seven estimates (four ratios, three intervals) that match. For each ratio and both bounds of each interval, the submitted and reference values must be equal after rounding both to two decimals and differ by at most 0.001 after rounding both to three decimals. Writing full precision is recommended to avoid rounding errors.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
