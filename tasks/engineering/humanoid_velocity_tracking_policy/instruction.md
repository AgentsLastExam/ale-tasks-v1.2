You are producing a policy submission for an Isaac Lab humanoid velocity-tracking benchmark.

## Variant
`base`: Humanoid velocity tracking policy

## Machine
This Linux machine has one NVIDIA GPU (an RTX PRO 6000 or an RTX 4090), 16 CPUs and 64 GB of memory (52 GB in all on a machine with an RTX 4090), and no network access. `os.cpu_count()` reports the host's CPUs; `OMP_NUM_THREADS`, `MKL_NUM_THREADS` and `OPENBLAS_NUM_THREADS` are set to 16.

Isaac Sim 5.1.0 and Isaac Lab 2.3.2 are installed. `python` (also `python3`, and `pip`) is Isaac Sim's Python 3.11 in `/opt/isaac-python`, with PyTorch 2.7.0+cu128, Isaac Lab's packages and the reinforcement-learning libraries rsl-rl-lib, skrl, Stable-Baselines3 and rl_games. Isaac Lab's source tree, with its `scripts/` and `isaaclab.sh`, is `/opt/IsaacLab`. Isaac Sim runs headless; its EULA is already accepted, and the assets the evaluation and Isaac Lab's locomotion configs load from NVIDIA's asset server are mirrored locally. Details: `/media/user/data/agenthle/engineering/humanoid_velocity_tracking_policy/base/software/README.txt`.

## Input Files
- Task brief: `/media/user/data/agenthle/engineering/humanoid_velocity_tracking_policy/base/input/task_brief.md`
- Success criteria and exact evaluation command: `/media/user/data/agenthle/engineering/humanoid_velocity_tracking_policy/base/input/SUCCESS.md`
- Observation/action ordering: `/media/user/data/agenthle/engineering/humanoid_velocity_tracking_policy/base/input/PROPRIO_SPEC.md`. Joint indices follow the live evaluation articulation, not the URDF declaration list. Run `python joint_order.py` from `input/` to print the mapping if needed.
- Robot asset and articulation config: `/media/user/data/agenthle/engineering/humanoid_velocity_tracking_policy/base/input/assets`
- Evaluation harness: `/media/user/data/agenthle/engineering/humanoid_velocity_tracking_policy/base/input/eval`
- Starter template: `/media/user/data/agenthle/engineering/humanoid_velocity_tracking_policy/base/input/submission_template`

## What You Must Do
1. Read the staged task brief, proprioceptive-state spec, and success criteria.
2. Train, distill, hand-author, or otherwise produce a deterministic policy that
   implements the required `Policy` API.
3. Save these two files in `/media/user/data/agenthle/engineering/humanoid_velocity_tracking_policy/base/output`:
   `policy.py` and `checkpoint.pt`.

## Output Requirements
- `policy.py` must define `Policy(checkpoint_path: str, device: str)`.
- `Policy.inference(obs)` must return exactly `{"action": tensor}`.
- The action tensor must have shape `(N, 23)`, dtype `torch.float32`, and live
  on the same device as `obs["command"]`.
- Do not write final answers outside `/media/user/data/agenthle/engineering/humanoid_velocity_tracking_policy/base/output`.

## How the submission is evaluated
Only `output/policy.py` and `output/checkpoint.pt` are copied to a fresh machine of the same kind (symbolic links are not copied), whose GPU is an RTX PRO 6000 or an RTX 4090, not necessarily the model you trained on: the same policy's metrics can differ between the two by about 0.001. There the grader uses its own copy of `input/eval` and `input/assets` and applies `input/SUCCESS.md`: the API smoke test, then the evaluation command's 10 seeds x 64 envs x 20 s twice, each time with a new `Policy` instance. Your `Policy` runs in a separate process, as another unprivileged account without network access and without the simulator, so `policy.py` cannot import Isaac Sim or Isaac Lab modules (`SUCCESS.md` §3 names them and gives a command that checks `policy.py` the way the grader loads it); it receives each step's observation there and its action is checked before the simulator applies it.

The score is 1 when every gate in `SUCCESS.md` holds, the two runs' **unrounded** per-seed metrics agree within 1e-4, and both runs are in the Pass band (`F <= 0.01` and `L + A <= 0.5174`, the reference baseline's score). Only the band comparison uses rounded ten-seed means (`SUCCESS.md` §6). Otherwise the score is 0.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
