You are working on a Linux VM to implement a meal-unannounced basal-only glucose controller in SimGlucose.

Visible task files:
- Task brief: `/home/user/simglucose_safe_basal_control_instance_1/base/input/public/task.md`
- Controller API: `/home/user/simglucose_safe_basal_control_instance_1/base/input/public/task_api.py`
- Submission format: `/home/user/simglucose_safe_basal_control_instance_1/base/input/public/submission_format.md`
- Public evaluator: `/home/user/simglucose_safe_basal_control_instance_1/base/input/public/evaluate_public.py`
- Agent runtime manifest: `/home/user/simglucose_safe_basal_control_instance_1/base/input/runtime_env/pyproject.toml`
- Agent runtime lockfile: `/home/user/simglucose_safe_basal_control_instance_1/base/input/runtime_env/uv.lock`

Write your submission under `/home/user/simglucose_safe_basal_control_instance_1/base/output/submission`.
Required files:
- `/home/user/simglucose_safe_basal_control_instance_1/base/output/submission/controller.py`
- `/home/user/simglucose_safe_basal_control_instance_1/base/output/submission/metadata.json`

Optional supporting files:
- `/home/user/simglucose_safe_basal_control_instance_1/base/output/submission/report.md`
- `/home/user/simglucose_safe_basal_control_instance_1/base/output/submission/assets/...`
- `/home/user/simglucose_safe_basal_control_instance_1/base/output/submission/training_code/...`

Rules:
- Follow the public observation/action contract exactly.
- The controller must expose either `build_controller()` or `SubmissionController`.
- Use only the staged task files as your source of truth.
- If you need Python dependencies for solving, install them yourself from `/home/user/simglucose_safe_basal_control_instance_1/base/input/runtime_env`.
