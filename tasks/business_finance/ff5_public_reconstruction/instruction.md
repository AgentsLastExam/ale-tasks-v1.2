You are working on a Linux finance benchmark task.

Read these staged files first:
- `/home/user/ff5_public_reconstruction/base/input/agent_prompt.md`
- `/home/user/ff5_public_reconstruction/base/input/README.md`
- `/home/user/ff5_public_reconstruction/base/input/manifest.json`

Task-local entry points:
- Browser launcher: `/home/user/ff5_public_reconstruction/base/software/browser`
- Python wrapper: `/home/user/ff5_public_reconstruction/base/software/python`
- UV wrapper: `/home/user/ff5_public_reconstruction/base/software/uv`

If you want the pinned Python runtime manifest, it is staged at:
- `/home/user/ff5_public_reconstruction/base/input/runtime_env/pyproject.toml`
- `/home/user/ff5_public_reconstruction/base/input/runtime_env/uv.lock`

Your job is to reconstruct the monthly U.S. Fama-French five factors from public data for exactly `2015-01` through `2026-02`, inclusive, following the full instructions in `agent_prompt.md`. Do not include any earlier or later month.

Write exactly one required file:
- `/home/user/ff5_public_reconstruction/base/output/ff5_factors_monthly_2015_onward.csv`

Output requirements:
- filename must be exactly `ff5_factors_monthly_2015_onward.csv`
- columns must be exactly `date,MKT_RF,SMB,HML,RMW,CMA`
- `date` format must be `YYYY-MM`
- values must be monthly factor values in percent units
- no duplicate dates

Constraints:
1. Follow the allowlist and workflow restrictions in `agent_prompt.md` and `manifest.json`.
2. If you install Python dependencies, use the staged runtime manifest rather than modifying benchmark-owned evaluator state.
3. Write only your task output under `/home/user/ff5_public_reconstruction/base/output`.
