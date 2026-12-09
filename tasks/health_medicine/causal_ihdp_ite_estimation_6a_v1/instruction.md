You are working on a Linux causal-inference benchmark. The machine has 4 CPUs and 15 GB of memory and no network access.

Read these staged solve-time inputs first:
- `/media/user/data/agenthle/health_medicine/causal_ihdp_ite_estimation_6a_v1/base/input/task_brief.md`
- `/media/user/data/agenthle/health_medicine/causal_ihdp_ite_estimation_6a_v1/base/input/task_readme.md`
- `/media/user/data/agenthle/health_medicine/causal_ihdp_ite_estimation_6a_v1/base/input/feature_schema.json`
- `/media/user/data/agenthle/health_medicine/causal_ihdp_ite_estimation_6a_v1/base/input/train.csv`
- `/media/user/data/agenthle/health_medicine/causal_ihdp_ite_estimation_6a_v1/base/input/dummy_test/test.csv`

`python` and `python3` are Python 3.12 with the pinned scientific Python stack installed (NumPy 1.26.4, pandas 2.2.3, SciPy 1.12.0, scikit-learn 1.4.2, joblib 1.5.3). This wrapper runs the same Python:
- `/media/user/data/agenthle/health_medicine/causal_ihdp_ite_estimation_6a_v1/base/software/python_with_task_deps.sh`

`os.cpu_count()` reports the host's CPUs; `OMP_NUM_THREADS`, `MKL_NUM_THREADS`, `OPENBLAS_NUM_THREADS` and `LOKY_MAX_CPU_COUNT` are set to 4.

Your job is to author `/media/user/data/agenthle/health_medicine/causal_ihdp_ite_estimation_6a_v1/base/output/predict.sh` so that the evaluator can later run:

`bash output/predict.sh <hidden_test_dir> output/output.csv`

from the task root.

When your script runs, it must create these required files:
- `/media/user/data/agenthle/health_medicine/causal_ihdp_ite_estimation_6a_v1/base/output/output.csv`
- `/media/user/data/agenthle/health_medicine/causal_ihdp_ite_estimation_6a_v1/base/output/artifacts/model_selection.csv`
- `/media/user/data/agenthle/health_medicine/causal_ihdp_ite_estimation_6a_v1/base/output/artifacts/overlap_diagnostics.csv`
- `/media/user/data/agenthle/health_medicine/causal_ihdp_ite_estimation_6a_v1/base/output/artifacts/subgroup_ite.csv`
- `/media/user/data/agenthle/health_medicine/causal_ihdp_ite_estimation_6a_v1/base/output/artifacts/run_notes.txt`

`output/output.csv` must have exactly these columns:
`replication,unit_id,mu0_hat,mu1_hat,ite_hat`

Rules:
- `ite_hat` must equal `mu1_hat - mu0_hat` row by row.
- You may keep helper code under `output/` and may emit extra artifact files if you want.
- Do not modify files under `input/`.
- Write solver-created files only under `/media/user/data/agenthle/health_medicine/causal_ihdp_ite_estimation_6a_v1/base/output`.

How the evaluator runs it:
- After you finish, `output/` is copied into a fresh copy of this machine: its regular files and directories with their permissions, hidden ones included (at most 100,000 entries in all). Symbolic links are not copied, and nothing you created outside `output/` is there.
- It deletes `output/output.csv` and the four artifacts, then runs `cd /media/user/data/agenthle/health_medicine/causal_ihdp_ite_estimation_6a_v1/base && bash output/predict.sh <hidden_test_dir> output/output.csv` as another unprivileged account, which owns the task directory and `output/`, with a new empty home directory, no network access and a limit of 3300 seconds. A script still running after 3300 seconds is stopped and scores 0. Processes it leaves running are stopped when it exits.
- `output.csv` and the four artifacts must then be regular files (not links) that follow the rules in `input/task_brief.md`; if any is missing or breaks a rule, the score is 0. Otherwise the score is `1 - S / 2.80`, clamped to [0, 1], where S is the official score of `input/task_readme.md`, the mean over the 100 replications of `sqrt(epsilon_PEHE)`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
