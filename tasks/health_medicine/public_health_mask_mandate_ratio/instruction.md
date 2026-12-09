You are working on a Linux machine to estimate the moment-in-time effect of a county-level mask mandate.

Visible task files:
- `/media/user/data/agenthle/health_medicine/public_health_mask_mandate_ratio/base/input/task_prompt.md`
- `/media/user/data/agenthle/health_medicine/public_health_mask_mandate_ratio/base/input/output_schema.json`
- `/media/user/data/agenthle/health_medicine/public_health_mask_mandate_ratio/base/input/county_panel.csv`
- `/media/user/data/agenthle/health_medicine/public_health_mask_mandate_ratio/base/input/matched_pairs.csv`

R 4.5.3 with MASS, nlme, splines, dplyr and jsonlite is installed, and `Rscript` is on PATH.

What you must do:
1. Read the staged task prompt and output schema.
2. Build the stacked matched-pair county-day analysis frame and engineer the required lagged features.
3. Fit the specified quasi-Poisson mixed model with the spline-by-treatment interaction.
4. Compute the policy-effect ratios at relative days 14, 28, and 42, their arithmetic mean over days 1..42, and the 95% confidence intervals at days 14, 28, and 42.
5. Write the results to `/media/user/data/agenthle/health_medicine/public_health_mask_mandate_ratio/base/output/results.json`.

Output rules:
- Write valid JSON only.
- Use exactly the nine keys listed in `output_schema.json`.
- Output numeric values, not strings.

Scoring: both counts must be exact. Each of the seven estimates (four ratios, three intervals with both bounds) must agree with the reference at two decimals and lie within 0.001 of it at three decimals; the score is the share of estimates that do.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
