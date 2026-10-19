You are working on an Ubuntu coding task about pricing American-style options with Monte Carlo and Longstaff-Schwartz regression.

Task directory:
- `/home/user/american_option_pricing_ls/base`

Visible input files:
- Problem specification: `/home/user/american_option_pricing_ls/base/input/problem_spec.md`
- Python runtime manifest: `/home/user/american_option_pricing_ls/base/input/runtime_env/pyproject.toml`
- Python lockfile: `/home/user/american_option_pricing_ls/base/input/runtime_env/uv.lock`
- Canonical Python wrapper: `/home/user/american_option_pricing_ls/base/software/python.sh`

Recommended workflow:
1. Change into `/home/user/american_option_pricing_ls/base`
2. Read `/home/user/american_option_pricing_ls/base/input/problem_spec.md` in full before coding
3. Use `"/home/user/american_option_pricing_ls/base/software/python.sh" your_script.py` or `"/home/user/american_option_pricing_ls/base/software/python.sh" -c "..."` to run Python with the staged NumPy/SciPy runtime
4. Implement your solver under `/home/user/american_option_pricing_ls/base/output`
5. Write every required artifact under `/home/user/american_option_pricing_ls/base/output`

Required outputs under `/home/user/american_option_pricing_ls/base/output`:
- `results.json`
- `exercise_boundary_tier2.npy`

Requirements:
- Use only Python + NumPy + SciPy. Do not use QuantLib, autograd, JAX, PyTorch, TensorFlow, or other financial / autodiff libraries.
- Use exact log-normal GBM simulation, not Euler discretization.
- Follow the fixed seeds, path counts, regression design, and output schema from `/home/user/american_option_pricing_ls/base/input/problem_spec.md`.
- Tier 1 and Tier 2 are required for any passing score; Tier 3 is required for full credit.
- If Tier 3 is incomplete, keep Tier 1 / Tier 2 outputs truthful rather than fabricating Tier 3 metrics.
- Do not modify files outside `/home/user/american_option_pricing_ls/base/output`.
