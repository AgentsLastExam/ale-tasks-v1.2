# Public Health Mask Mandate Ratio

Use the staged matched-pair county panel to estimate how the fixed-effect mandate/control incidence ratio changes relative to day -14. This comparison alone does not establish a causal effect.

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
5. Fit the following log-link quasi-Poisson mixed model by penalized quasi-likelihood. `MASS::glmmPQL` in R is one implementation, not a required routine. Equivalent implementations must preserve the model's mean and variance structure, including estimated dispersion, for both the contrasts and their uncertainty.
   - response formula: `inc_s ~ bs(conti_time, df = 3) * mask_grp + temp_mean + temp2 + visit_mean + popdens_s + DIABETES + PovRatioLT2 + baseinc_s_log`
   - `baseinc_s_log` is a linear covariate, not an offset term
   - temperature adjustment with `temp_mean` and `temp2`
   - linear adjusters for `visit_mean`, `popdens_s`, `DIABETES`, `PovRatioLT2`
   - random effects: `~ 1 + conti_time | group_id / fips`
6. Let `beta` be the three fixed-effect coefficients on `mask_grp x bs(conti_time)`, in the same order as the columns of the fitted spline basis `B`.
7. Evaluate `ratio(d) = exp(B(d) * beta)` at `d = 14, 28, 42` and compute the arithmetic mean over `d = 1..42`.
   At equal covariate values, `ratio(d)` is the fixed-effect mandate/control incidence ratio on day `d` divided by that on day -14. The fitted basis is zero at day -14, so `ratio(-14) = 1`. Keep the `mask_grp` main effect in the model; it cancels in this comparison. A value below 1 means the group ratio has fallen since day -14, not necessarily that incidence is lower in mandate counties than in controls.
8. When computing `B(d)`, reuse the fitted spline basis or reconstruct the same basis with the fitted knots and boundaries. Do not re-estimate them from the prediction days.
9. Report a 95% confidence interval for `ratio(d)` at `d = 14, 28, 42`: a Wald interval on the log scale, from the fitted covariance matrix of `beta`.
10. Write `results.json` in the writable output directory with exactly these keys:
   - `n_pairs`: the number of matched pairs in `matched_pairs.csv`
   - `n_unique_counties`: the number of distinct counties in `matched_pairs.csv`
   - `ratio_week2`, `ratio_week4`, `ratio_week6`: `ratio(14)`, `ratio(28)`, `ratio(42)`
   - `ratio_avg_6wk`: the mean of `ratio(d)` over `d = 1..42`
   - `ci_week2`, `ci_week4`, `ci_week6`: each `[lower, upper]` for `ratio(14)`, `ratio(28)`, `ratio(42)`

Rules:

- Use only the staged input files.
- Follow the specified analysis. Only the numerical results in `results.json` are graded, not the fitting process.
- Keys must match exactly.
- Output numeric values, not strings. Writing full precision is recommended to avoid rounding errors.
