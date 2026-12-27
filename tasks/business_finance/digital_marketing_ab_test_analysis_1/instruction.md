You are working on a Linux machine to complete a digital marketing A/B test analysis.

Visible task files:
- `/media/user/data/agenthle/business_finance/digital_marketing_ab_test_analysis_1/base/input/experiment_brief.md`
- `/media/user/data/agenthle/business_finance/digital_marketing_ab_test_analysis_1/base/input/historical_metrics.csv`
- `/media/user/data/agenthle/business_finance/digital_marketing_ab_test_analysis_1/base/input/eligible_population.csv`
- `/media/user/data/agenthle/business_finance/digital_marketing_ab_test_analysis_1/base/input/exclusion_rules.yaml`
- `/media/user/data/agenthle/business_finance/digital_marketing_ab_test_analysis_1/base/input/active_experiment_customers.csv`
- `/media/user/data/agenthle/business_finance/digital_marketing_ab_test_analysis_1/base/input/experiment_results_raw.csv`
- `/media/user/data/agenthle/business_finance/digital_marketing_ab_test_analysis_1/base/input/runtime_env/pyproject.toml`
- `/media/user/data/agenthle/business_finance/digital_marketing_ab_test_analysis_1/base/input/runtime_env/uv.lock`

The packages pinned in `runtime_env/uv.lock` are installed in the system Python (`python`).

Write exactly these outputs under `/media/user/data/agenthle/business_finance/digital_marketing_ab_test_analysis_1/base/output`:

1. `randomization_assignment.csv` — CSV with columns `metric,value`.
   Required rows (one per metric): `n_control`, `n_treatment`, `ratio`
   (treatment/control ratio), `srm_chi2`, `srm_pvalue`, `srm_pass`.
   Compute the sample-ratio mismatch (SRM) chi-squared test over the
   **full** `experiment_results_raw.csv` population (do NOT filter by
   exclusion rules — use every row in the raw results file).
   Test against equal 1:1 allocation using Pearson chi-square with
   1 degree of freedom (no continuity correction); `srm_pass` is True
   exactly when `srm_pvalue > 0.01`.

2. `experiment_results.tsv` — tab-separated file with exactly 4 rows
   (one per metric: `opened_rate`, `clicked_rate`, `converted_rate`,
   `unsubscribed_rate`). Columns: `metric`, `is_primary` (True/False),
   `control_rate`, `treatment_rate`, `absolute_lift`,
   `relative_lift_pct`, `ci_lower_95`, `ci_upper_95`, `z_statistic`,
   `p_value_raw`, `significant_at_05` (True/False), `bh_rank`,
   `bh_threshold`, `bh_significant` (True/False). The last three
   Benjamini-Hochberg columns apply only to secondary metrics; leave
   them blank for the primary metric. Rates are computed over delivered
   emails from the **full** `experiment_results_raw.csv` (do NOT apply
   exclusion rules). If both arms have the same boundary rate (both 0%
   or both 100%), `z_statistic` and `p_value_raw` may be left blank as
   undefined, or reported as the conventional `0.0` and `1.0`. Use
   `p_value_raw=1.0` when ranking that metric for BH correction.
   Use the pooled, two-sided two-proportion z test without continuity correction
   and unpooled Wald 95% confidence intervals on the rate difference. Use
   the standard normal 97.5th percentile (1.959964 or 1.96 is also fine)
   for both endpoints; round only for export. Prefer six or more decimal
   places in rate units; correctly rounded four-decimal bounds are accepted.
   `absolute_lift` is the treatment
   rate minus the control rate; `relative_lift_pct` is the relative increase
   over control expressed as a percentage. `significant_at_05` means p < 0.05.
   Apply Benjamini-Hochberg step-up correction to the three secondary metrics
   at FDR 0.05. `bh_rank` is the 1-based ascending raw-p-value rank,
   `bh_threshold` is its BH critical value, and `bh_significant` is the
   resulting step-up rejection decision.

3. `experiment_report.md` — Markdown report (at most 120,000 characters) that includes:
   the required per-arm sample size (from a power analysis on
   `historical_metrics.csv`), a clear **Recommendation** section
   containing the word "ship" or "hold", and the observed absolute
   lift on the primary metric. Recommend **ship** only when the primary
   metric is significant at 0.05 and the treatment unsubscribe lift is
   at most 0.5 percentage points; otherwise recommend **hold**.
   Explain how the observed primary significance and the observed unsubscribe
   change against that limit lead to your decision. Concise prose or a table
   is fine. Keep any other results you discuss consistent with the data;
   separate business caveats from the policy decision.
   For power, use equal 1:1 allocation, two-sided alpha=0.05, 80% power,
   and the arithmetic mean of historical `open_rate` as the baseline rate.
   The minimum detectable effect is an absolute increase of 0.03.
   Report the normal-approximation two-proportion per-arm sample size,
   rounded up to an integer. For power, retain enough precision to obtain
   the same integer as with full-precision normal quantiles.
   Use the midpoint of the planned rates for pooled variance and the two
   planned rates for unpooled variance. Mixed (pooled null, unpooled
   alternative), pooled or unpooled normal approximations and Cohen's h
   normal-power analysis with the same inputs are supported. Distinguish any
   alternative estimates from observed enrollment or sensitivity scenarios.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
