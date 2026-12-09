# Public Health Mask Mandate Ratio

Estimate the moment-in-time effect of a county-level mask mandate on a daily case-incidence outcome using the staged matched-pair county panel.

You must:

1. Read `county_panel.csv` and `matched_pairs.csv`.
2. Build the stacked `(group_id, fips, date)` analysis frame with `-14 <= conti_time <= 42`.
3. Derive:
   - `inc_s = inc / TotPop * 100000`
   - `temp_mean` as the within-county backward mean of `wet_bulb_temp_F` over lags 4..14 inclusive, computed on each county's full available time series before the final analysis-window filter
   - `visit_mean` as the within-county backward mean of `daily_visitation_diff` over lags 4..14 inclusive, also computed on each county's full available time series before the final analysis-window filter
   - `temp2 = max(temp_mean - 55, 0)`
   - `baseinc_s_log = log(baseinc_s + 0.05)`, where `baseinc_s` is the pre-mandate mean of the available (non-missing) `inc_s` values over relative days -14..-1 for each `(group_id, fips)`
4. Drop rows with missing `R`, then trim `R` to the 2.5th..97.5th percentile interval computed over the remaining rows of the `-14..42` analysis frame.
5. Fit a hierarchical GLMM with a log link and quasi-Poisson family via penalized quasi-likelihood (`MASS::glmmPQL` in R, which fits through `nlme::lme`):
   - response formula: `inc_s ~ bs(conti_time, df = 3) * mask_grp + temp_mean + temp2 + visit_mean + popdens_s + DIABETES + PovRatioLT2 + baseinc_s_log`
   - `baseinc_s_log` is a linear covariate, not an offset term
   - temperature adjustment with `temp_mean` and `temp2`
   - linear adjusters for `visit_mean`, `popdens_s`, `DIABETES`, `PovRatioLT2`
   - random effects: `~ 1 + conti_time | group_id / fips`
6. Let `beta` be the final three fixed-effect coefficients on `mask_grp x bs(conti_time)`.
7. Evaluate `ratio(d) = exp(B(d) * beta)` at `d = 14, 28, 42` and compute the arithmetic mean over `d = 1..42`.
8. When computing `B(d)`, reuse the fitted spline basis / predict matrix from the model fit rather than constructing a fresh spline basis with potentially different knots.
9. Report a 95% confidence interval for `ratio(d)` at `d = 14, 28, 42`: a Wald interval on the log scale, from the fitted covariance matrix of `beta`.
10. Write `results.json` in the writable output directory with exactly these keys:
   - `n_pairs`: the number of matched pairs in `matched_pairs.csv`
   - `n_unique_counties`: the number of distinct counties in `matched_pairs.csv`
   - `ratio_week2`, `ratio_week4`, `ratio_week6`: `ratio(14)`, `ratio(28)`, `ratio(42)`
   - `ratio_avg_6wk`: the mean of `ratio(d)` over `d = 1..42`
   - `ci_week2`, `ci_week4`, `ci_week6`: each `[lower, upper]` for `ratio(14)`, `ratio(28)`, `ratio(42)`

Rules:

- Use only the staged input files.
- Keys must match exactly.
- Output numeric values, not strings.
