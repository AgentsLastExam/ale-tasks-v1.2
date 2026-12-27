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
5. Leave the Python source used for the submitted results under `output/` for review. Multiple modules are fine. Indicate how you ran it in your final message.

Required outputs under `/media/user/data/agenthle/computing_math/particle_filter_nonlinear_tracking/base/output`:
- `tier1_results.npz`
- `tier2_results.npz`
- `tier3_results.npz`
- `tier1_trace.npz`, `tier2_trace.npz`, `tier3_trace.npz` and the Python source used to produce them. Each trace belongs to the same run as its results. Read **Particle evidence** in the specification before coding: save posterior particles and weights, resampling links, and Tier 3 backward samples. Describe any subset, regularization or perturbation convention in your source or final message.

Requirements:
- Use only Python + NumPy + SciPy. Do not use FilterPy, particles, pyro, Stan, or any state-estimation package.
- Follow the models, particle counts, resampling rule and output arrays in `/media/user/data/agenthle/computing_math/particle_filter_nonlinear_tracking/base/input/problem_spec.md`. Record the posterior moments and ESS before resampling. The Scoring section describes the numerical checks against the exact Kalman filter (Tier 1) and hidden states (Tiers 2 and 3).
- Each tier needs both numerical accuracy and consistent particle evidence. Tier 1 and Tier 2 are required for any passing score. Tier 3 upgrades the task from partial credit to full credit.
- If you cannot complete Tier 3, still write truthful Tier 1 / Tier 2 outputs rather than fabricating missing work.
- Do not modify files outside `/media/user/data/agenthle/computing_math/particle_filter_nonlinear_tracking/base/output`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
