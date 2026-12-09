You are working on an Ubuntu coding task about particle filtering for nonlinear tracking.

Task directory:
- `/media/user/data/agenthle/computing_math/particle_filter_nonlinear_tracking/base`

Visible input files:
- Problem specification: `/media/user/data/agenthle/computing_math/particle_filter_nonlinear_tracking/base/input/problem_spec.md`
- Tier 1 observations: `/media/user/data/agenthle/computing_math/particle_filter_nonlinear_tracking/base/input/tier1.npz`
- Tier 2 observations: `/media/user/data/agenthle/computing_math/particle_filter_nonlinear_tracking/base/input/tier2.npz`
- Tier 3 observations and sensor schedule: `/media/user/data/agenthle/computing_math/particle_filter_nonlinear_tracking/base/input/tier3.npz`

Recommended workflow:
1. Change into `/media/user/data/agenthle/computing_math/particle_filter_nonlinear_tracking/base`
2. Read `/media/user/data/agenthle/computing_math/particle_filter_nonlinear_tracking/base/input/problem_spec.md` in full before coding
3. Implement your filters and smoother in Python (`python` has NumPy and SciPy), for example in `/media/user/data/agenthle/computing_math/particle_filter_nonlinear_tracking/base/output/pf_solver.py`
4. Run them on the supplied observations and write the results under `/media/user/data/agenthle/computing_math/particle_filter_nonlinear_tracking/base/output`

Required outputs under `/media/user/data/agenthle/computing_math/particle_filter_nonlinear_tracking/base/output`:
- `tier1_results.npz`
- `tier2_results.npz`
- `tier3_results.npz`

Requirements:
- Use only Python + NumPy + SciPy. Do not use FilterPy, particles, pyro, Stan, or any state-estimation package.
- Follow the models, particle counts, resampling rule and output arrays in `/media/user/data/agenthle/computing_math/particle_filter_nonlinear_tracking/base/input/problem_spec.md`; its Scoring section says how each tier is checked against the hidden true states.
- Tier 1 and Tier 2 are required for any passing score. Tier 3 upgrades the task from partial credit to full credit.
- If you cannot complete Tier 3, still write truthful Tier 1 / Tier 2 outputs rather than fabricating missing work.
- Do not modify files outside `/media/user/data/agenthle/computing_math/particle_filter_nonlinear_tracking/base/output`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
