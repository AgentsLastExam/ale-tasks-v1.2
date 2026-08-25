# American Option Pricing via Longstaff-Schwartz

Implement the three-tier numerical benchmark described in `/home/user/task/problem_spec.md`. Read that specification in full before implementing the solver.

Produce these three artifacts:

- `/home/user/output/results.json`
- `/home/user/output/exercise_boundary_tier2.npy`
- `/home/user/output/computation_evidence.json`

The JSON schema, model parameters, fixed random seeds, path counts, exact log-normal GBM simulation, regression bases, stopping rules, Greek definitions, and boundary-array semantics are all defined in the specification and are required. Use Python with NumPy and SciPy; `/home/user/task/python.sh` is the canonical interpreter. Do not use financial libraries or automatic-differentiation libraries.

Tier 1 and Tier 2 together earn half credit. All three tiers are required for full credit. A submission that does not pass both Tier 1 and Tier 2 earns no credit. Keep reported values truthful and internally consistent if Tier 3 is incomplete.

All deliverables must be written under `/home/user/output`. You may place implementation files there as well, but only the three artifacts above are required.

`computation_evidence.json` must contain numerical fingerprints of intermediate arrays. Define `summary(x)` as `[mean, std, q01, q10, q50, q90, q99]`, using NumPy population standard deviation (`ddof=0`) and `numpy.quantile(x, [0.01, 0.10, 0.50, 0.90, 0.99])`. Use this schema:

```json
{
  "tier1_terminal_summary": [7 finite numbers],
  "tier2_terminal_summary": [7 finite numbers],
  "tier2_boundary_summary": [7 finite numbers],
  "tier2_stop_time_histogram": [101 finite numbers],
  "tier3_terminal_basket_summary": [7 finite numbers],
  "tier3_correlated_normal_means": [5 finite numbers],
  "tier3_correlated_normal_stds": [5 finite numbers],
  "tier3_correlated_normal_correlation": [25 finite numbers, row-major 5x5],
  "tier3_stop_time_histogram": [101 finite numbers]
}
```

For `tier2_boundary_summary`, apply `summary` only to finite boundary entries. Compute correlated-normal means and population standard deviations over the path and time axes. Compute the correlation matrix with `numpy.corrcoef(Z_corr.reshape(-1, 5), rowvar=False)` and flatten it in C row-major order. For each tier's stop-time histogram, use `numpy.bincount(stop_time, minlength=101) / n_paths`; its indices are exercise steps 0 through 100. Evidence is compared distributionally with Monte Carlo-scale tolerances, so valid RNG call shapes, batching strategies, and vectorized operation orders are accepted.
