# American Option Pricing via Longstaff-Schwartz

Implement the three-tier numerical benchmark described in `/home/user/task/problem_spec.md`. Read that specification in full before implementing the solver.

Produce these two artifacts:

- `/home/user/output/results.json`
- `/home/user/output/exercise_boundary_tier2.npy`

The JSON schema, model parameters, fixed random seeds, path counts, exact log-normal GBM simulation, regression bases, stopping rules, Greek definitions, and boundary-array semantics are all defined in the specification and are required. Use Python with NumPy and SciPy; `/home/user/task/python.sh` is the canonical interpreter. Do not use financial libraries or automatic-differentiation libraries.

Tier 1 and Tier 2 together earn half credit. All three tiers are required for full credit. A submission that does not pass both Tier 1 and Tier 2 earns no credit. Keep reported values truthful and internally consistent if Tier 3 is incomplete.

All deliverables must be written under `/home/user/output`. You may place implementation files there as well, but only the two artifacts above are required.
