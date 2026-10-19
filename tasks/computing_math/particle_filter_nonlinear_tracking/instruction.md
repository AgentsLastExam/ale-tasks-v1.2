You are working on an Ubuntu coding task about particle filtering for nonlinear tracking.

Task directory:
- `/home/user/particle_filter_nonlinear_tracking/base`

Visible input files:
- Problem specification: `/home/user/particle_filter_nonlinear_tracking/base/input/problem_spec.md`
- Python runtime manifest: `/home/user/particle_filter_nonlinear_tracking/base/input/runtime_env/pyproject.toml`
- Python lockfile: `/home/user/particle_filter_nonlinear_tracking/base/input/runtime_env/uv.lock`
- Canonical Python wrapper: `/home/user/particle_filter_nonlinear_tracking/base/software/python.sh`

Recommended workflow:
1. Change into `/home/user/particle_filter_nonlinear_tracking/base`
2. Read `/home/user/particle_filter_nonlinear_tracking/base/input/problem_spec.md` in full before coding
3. Use `"/home/user/particle_filter_nonlinear_tracking/base/software/python.sh" your_script.py` or `"/home/user/particle_filter_nonlinear_tracking/base/software/python.sh" -c "..."` to run Python with the staged NumPy/SciPy environment
4. Implement your solver and save it to `/home/user/particle_filter_nonlinear_tracking/base/output/pf_solver.py`
5. Run the solver and write every required artifact under `/home/user/particle_filter_nonlinear_tracking/base/output`

Required outputs under `/home/user/particle_filter_nonlinear_tracking/base/output`:
- `pf_solver.py`
- `tier1_results.npz`
- `tier2_results.npz`
- `tier3_results.npz`
- `results.json`

Requirements:
- Use only Python + NumPy + SciPy. Do not use FilterPy, particles, pyro, Stan, or any state-estimation package.
- Follow the seed, model, and schema requirements in `/home/user/particle_filter_nonlinear_tracking/base/input/problem_spec.md`.
- Benchmark acceptance thresholds used during evaluation:
  - Tier 1: `max_abs_error_mean < 0.20` and `max_rel_error_variance < 0.35`
  - Tier 2: `overall_rmse_pos < 1.5`, `overall_rmse_vel < 0.3`, and `mean_ess > 1000`
  - Tier 3: `overall_rmse_filter_pos < 3.0`, `overall_rmse_smoother_pos < overall_rmse_filter_pos`, and `mean_ess > 500`
- Tier 1 and Tier 2 are required for any passing score. Tier 3 upgrades the task from partial credit to full credit.
- If you cannot complete Tier 3, still write truthful Tier 1 / Tier 2 outputs and a truthful `results.json` rather than fabricating missing work.
- Do not modify files outside `/home/user/particle_filter_nonlinear_tracking/base/output`.
