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

Save at least 1,000 finite states in each trajectory array. Tier 2 timestamps must be strictly increasing, starting at zero and including the final state.

Tier 3 uses the full_mee_j2_minimum_fuel_v2 contract in the staged specification. Minimize fuel over exactly 300 days using full osculating MEE+J2 and variable throttle. Submit the 15-column state/costate trajectory and the RTN thrust-fraction vectors defined in the output contract.

The score is binary: every acceptance criterion listed at the end of the problem specification must hold for all three tiers.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
