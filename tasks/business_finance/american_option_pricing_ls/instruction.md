# American Option Pricing via Longstaff-Schwartz

Implement the three-tier numerical benchmark described in `/home/user/task/problem_spec.md`. Read that specification in full before implementing the solver.

Produce these two artifacts:

- `/home/user/output/results.json`
- `/home/user/output/exercise_boundary_tier2.npy`
- `/home/user/output/computation_evidence.json`

The JSON schema, model parameters, fixed random seeds, path counts, exact log-normal GBM simulation, regression bases, stopping rules, Greek definitions, and boundary-array semantics are all defined in the specification and are required. Use Python with NumPy and SciPy; `/home/user/task/python.sh` is the canonical interpreter. Do not use financial libraries or automatic-differentiation libraries.

Tier 1 and Tier 2 together earn half credit. All three tiers are required for full credit. A submission that does not pass both Tier 1 and Tier 2 earns no credit. Keep reported values truthful and internally consistent if Tier 3 is incomplete.

All deliverables must be written under `/home/user/output`. You may place implementation files there as well, but only the three artifacts above are required.

`computation_evidence.json` must contain SHA-256 digests of canonical intermediate arrays. For floating arrays, first apply `numpy.round(value, 10)`, convert with `numpy.asarray(..., dtype="<f8", order="C")`, and make the result C-contiguous. For stop times, convert with `numpy.asarray(value, dtype="<i8", order="C")` and make it C-contiguous. Hash `array.tobytes(order="C")`. Use lowercase `sha256:<64 hex>` strings with this schema:

```json
{
  "tier1_terminal_prices_f8": "sha256:...",
  "tier2_terminal_prices_f8": "sha256:...",
  "tier2_exercise_boundary_f8": "sha256:...",
  "tier3_terminal_basket_f8": "sha256:...",
  "tier3_correlated_normals_f8": "sha256:...",
  "tier3_stop_times_i8": "sha256:..."
}
```

Here, terminal-price and terminal-basket arrays are in path order, `tier3_correlated_normals_f8` is the complete `(n_paths, n_steps, n_assets)` correlated-normal array, and stop times are the integer exercise-step indices returned by backward induction. These evidence values are required for the corresponding tiers and are checked against protected fixed-seed references.
