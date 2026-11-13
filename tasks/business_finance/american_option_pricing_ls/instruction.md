You are working on an Ubuntu coding task about pricing American-style options with Monte Carlo and Longstaff-Schwartz regression.

Task directory:
- `/media/user/data/agenthle/business_finance/american_option_pricing_ls/base`

Visible input files:
- Problem specification: `/media/user/data/agenthle/business_finance/american_option_pricing_ls/base/input/problem_spec.md`
- Python runtime manifest: `/media/user/data/agenthle/business_finance/american_option_pricing_ls/base/input/runtime_env/pyproject.toml`
- Python lockfile: `/media/user/data/agenthle/business_finance/american_option_pricing_ls/base/input/runtime_env/uv.lock`
- Canonical Python wrapper: `/media/user/data/agenthle/business_finance/american_option_pricing_ls/base/software/python.sh`

Recommended workflow:
1. Change into `/media/user/data/agenthle/business_finance/american_option_pricing_ls/base`
2. Read `/media/user/data/agenthle/business_finance/american_option_pricing_ls/base/input/problem_spec.md` in full before coding
3. Use `"/media/user/data/agenthle/business_finance/american_option_pricing_ls/base/software/python.sh" your_script.py` or `"/media/user/data/agenthle/business_finance/american_option_pricing_ls/base/software/python.sh" -c "..."` to run Python with the staged NumPy/SciPy runtime
4. Implement your solver under `/media/user/data/agenthle/business_finance/american_option_pricing_ls/base/output`
5. Write every required artifact under `/media/user/data/agenthle/business_finance/american_option_pricing_ls/base/output`

Required outputs under `/media/user/data/agenthle/business_finance/american_option_pricing_ls/base/output`:
- `results.json`
- `exercise_boundary_tier2.npy`

Requirements:
- Use only Python + NumPy + SciPy. Do not use QuantLib, autograd, JAX, PyTorch, TensorFlow, or other financial / autodiff libraries.
- Use exact log-normal GBM simulation, not Euler discretization.
- Follow the fixed seeds, path counts, regression design, and output schema from `/media/user/data/agenthle/business_finance/american_option_pricing_ls/base/input/problem_spec.md`.
- Tier 1 and Tier 2 are required for any passing score; Tier 3 is required for full credit.
- If Tier 3 is incomplete, keep Tier 1 / Tier 2 outputs truthful rather than fabricating Tier 3 metrics.
- Do not modify files outside `/media/user/data/agenthle/business_finance/american_option_pricing_ls/base/output`.

Complete the task fully autonomously and to the best of your ability. Write the final results to the task's output directory exactly as requested.
Do not get stuck in a failure loop. Only when the task is genuinely infeasible after thorough exploration, write infeasible.txt in the output directory with the specific reason.