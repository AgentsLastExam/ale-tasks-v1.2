# Task Prompt

Solve the low-thrust LEO-to-GEO transfer described in `problem_spec.md`.

Create the required files under `output/`:

- `results.json`
- `tier2_trajectory.npy`
- `tier3_trajectory.npy`
- `tier3_control.npy`

Also retain the source used for all three tiers under `output/implementation/` for inspection as specified in “Implementation evidence” in `problem_spec.md`. Include all specified JSON fields. See the acceptance criteria for reporting precision and the knot-by-knot Tier 3 replay used in binary numerical grading.

You may use Python, NumPy, and SciPy: `python3` (Python 3.12) has NumPy 1.26.4 and SciPy 1.11.4 installed. Do not use astrodynamics packages or trajectory optimization packages.
