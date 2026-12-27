You are working on a Linux machine with 4 CPUs and no network access.

Task root:
- `/media/user/data/agenthle/engineering/aerospace_low_thrust_trajectory/base`

Visible files:
- Problem specification: `/media/user/data/agenthle/engineering/aerospace_low_thrust_trajectory/base/input/problem_spec.md`
- Task prompt: `/media/user/data/agenthle/engineering/aerospace_low_thrust_trajectory/base/input/task_prompt.md`
- Output contract: `/media/user/data/agenthle/engineering/aerospace_low_thrust_trajectory/base/input/output_contract.json`

Required output directory:
- `/media/user/data/agenthle/engineering/aerospace_low_thrust_trajectory/base/output`

Create the result and trajectory files specified in the staged problem specification and output contract directly under the output directory. Use `python3` (Python 3.12, with NumPy 1.26.4 and SciPy 1.11.4) for Python/NumPy/SciPy work. Do not modify files under `/media/user/data/agenthle/engineering/aerospace_low_thrust_trajectory/base/input`.

Implement the orbital mechanics and optimal control yourself. General-purpose numerical libraries are allowed; astrodynamics and trajectory-optimization packages are not. Retain the actual source for all three tiers in `/media/user/data/agenthle/engineering/aerospace_low_thrust_trajectory/base/output/implementation/` for inspection, including the entry points and settings used to produce the four numerical files. See “Implementation evidence” in the specification.

Save at least 1,000 finite states in each trajectory array. Tier 2 timestamps must be strictly increasing, starting at zero and including the final state.

Tier 3 uses the full_mee_j2_minimum_fuel_v2 contract in the staged specification. Minimize fuel over exactly 300 days using full osculating MEE+J2 and variable throttle. Submit the 15-column state/costate trajectory and the RTN thrust-fraction vectors defined in the output contract.

The numerical score is binary: every acceptance criterion listed at the end of the problem specification must hold for all three tiers. The source is required for a separate implementation audit. Include the method descriptions and derived fields in `results.json`. For Tier 3 self-checks, distinguish the verifier's integration stops at every control knot from its smaller set of comparison rows.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
