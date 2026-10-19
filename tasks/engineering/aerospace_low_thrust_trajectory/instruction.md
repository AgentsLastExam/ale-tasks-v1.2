You are working on a Linux VM.

Task root:
- `/home/user/aerospace_low_thrust_trajectory/base`

Visible files:
- Problem specification: `/home/user/aerospace_low_thrust_trajectory/base/input/problem_spec.md`
- Task prompt: `/home/user/aerospace_low_thrust_trajectory/base/input/task_prompt.md`
- Output contract: `/home/user/aerospace_low_thrust_trajectory/base/input/output_contract.json`
- Python runtime manifest: `/home/user/aerospace_low_thrust_trajectory/base/input/runtime_env/pyproject.toml`
- Task-scoped Python entry point: `/home/user/aerospace_low_thrust_trajectory/base/software/python`
- uv entry point: `/home/user/aerospace_low_thrust_trajectory/base/software/uv`

Required output directory:
- `/home/user/aerospace_low_thrust_trajectory/base/output`

Create the result and trajectory files specified in the staged problem specification and output contract directly under the output directory. Use `/home/user/aerospace_low_thrust_trajectory/base/software/python` for Python/NumPy/SciPy work. If the task-scoped Python runtime is missing, use `/home/user/aerospace_low_thrust_trajectory/base/software/uv` and `/home/user/aerospace_low_thrust_trajectory/base/input/runtime_env/pyproject.toml` to create or repair it under `/home/user/aerospace_low_thrust_trajectory/base/.runtime_env`. Do not modify files under `/home/user/aerospace_low_thrust_trajectory/base/input`.

Save at least 1,000 finite states in each trajectory array. Tier 2 timestamps must be strictly increasing, starting at zero and including the final state.

Tier 3 uses the full_mee_j2_minimum_fuel_v2 contract in the staged specification. Minimize fuel over exactly 300 days using full osculating MEE+J2 and variable throttle. Submit the 15-column state/costate trajectory and the RTN thrust-fraction vectors defined in the output contract.
