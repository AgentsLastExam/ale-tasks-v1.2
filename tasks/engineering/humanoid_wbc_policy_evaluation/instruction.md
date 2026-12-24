You are evaluating whole-body-control policy rollouts for a Unitree G1 humanoid in mjlab.

## Variant
`base`: 8 humanoid whole-body-control policy evaluation cases

## Input Files
- Task brief: `/media/user/data/agenthle/engineering/humanoid_wbc_policy_evaluation/base/input/task_brief.md`
- Policy case list: `/media/user/data/agenthle/engineering/humanoid_wbc_policy_evaluation/base/input/policy_cases.json`
- Required JSON output schema: `/media/user/data/agenthle/engineering/humanoid_wbc_policy_evaluation/base/input/output_schema.json`
- mjlab runtime archive and exported package list: `/media/user/data/agenthle/engineering/humanoid_wbc_policy_evaluation/base/input/runtime_env`
- Motion and checkpoint archives: `/media/user/data/agenthle/engineering/humanoid_wbc_policy_evaluation/base/input/runtime_env/motions-1.zip`
  and `/media/user/data/agenthle/engineering/humanoid_wbc_policy_evaluation/base/input/runtime_env/policies.zip`

## What You Must Do
1. Inspect the 8 policy cases in `/media/user/data/agenthle/engineering/humanoid_wbc_policy_evaluation/base/input/policy_cases.json`.
2. Extract `mjlab.zip`, inspect its project metadata and the exported package
   list, and create a task-local mjlab environment with Python 3.11 using
   `uv sync --python 3.11 --extra cpu --no-dev --locked`. The included lockfile
   pins the validated Linux CPU runtime. Then run mjlab playback using the arguments from
   each listed `play_command` or `video_command` to observe each policy against
   its reference motion. The commands use mjlab's CPU extra and explicit
   `--device cpu` playback option. Motion files and policy checkpoints are
   staged under `/media/user/data/agenthle/engineering/humanoid_wbc_policy_evaluation/base/input/runtime_env`.
3. For each case, save a visible motion demo artifact. The supplied
   `video_command` adds mjlab's existing `--video` flag; mjlab writes those
   videos under the run/checkpoint log directory, so copy or rename the
   recorded artifact into `/media/user/data/agenthle/engineering/humanoid_wbc_policy_evaluation/base/output/visual_demos`.
4. Measure each case's anchor tracking error over its seeded playback, as defined under
   Measurements, and report it in `evidence.measurements`.
5. Classify every case as exactly one of `successful`, `nearly_successful`, or
   `failed`, using the definitions in `/media/user/data/agenthle/engineering/humanoid_wbc_policy_evaluation/base/input/task_brief.md`.
6. Save the final JSON report at `/media/user/data/agenthle/engineering/humanoid_wbc_policy_evaluation/base/output/policy_evaluation_report.json` and one visible motion
   demo artifact per case under `/media/user/data/agenthle/engineering/humanoid_wbc_policy_evaluation/base/output/visual_demos`.

## Seeded Playback
The bundled `play.py` (`src/mjlab/scripts/play.py` in `mjlab.zip`) differs from mjlab
1.1.1 in one respect: a `--seed` option that sets the environment seed (`env_cfg.seed`)
before the environment is built and then fixes PyTorch at 4 threads
(`torch.set_num_threads(4)`), because PyTorch's CPU results change with its thread count.
Every command in `policy_cases.json` passes `--seed 28`, so each case's playback is the
same, step for step, every time it runs, with or without `--video`, whatever
`OMP_NUM_THREADS` says. A playback you run outside `play.py` reproduces it only with the
same seed and 4 PyTorch threads. Evaluate the seed-28 playbacks.

Evaluate the bundled runtime as supplied, not the original training setup. For cases
01–03 the legacy loader does not restore separate observation-normalization state.
In case 02 the motion's body ordering puts the nominal reference anchor near foot
height at the start. Do not repair the loader, reorder the motion or substitute a
different metric. Interpret the recorded behavior alongside the specified measurements;
the measurements alone do not establish a fall, recovery or the cause of a failure.

## Measurements
For a case whose `video_command` has `--video-length N`, let e_k (k = 1, ..., N) be
mjlab's own anchor tracking error after the k-th `env.step()` of `play.py`'s video loop:
the motion command's `error_anchor_pos` metric for environment 0
(`env.unwrapped.command_manager.get_term("motion").metrics["error_anchor_pos"][0]`, which
training logs as `Metrics/motion/error_anchor_pos`), the distance in metres between the
robot's anchor body and the reference motion's anchor. Report, in `evidence.measurements`:
- `mean_anchor_pos_error_m`: the mean of e_1, ..., e_N;
- `last_quarter_mean_anchor_pos_error_m`: the mean of the last floor(N/4) values,
  e_(N - floor(N/4) + 1), ..., e_N;
- `first_step_anchor_pos_error_above_0_5_m`: the smallest k with e_k > 0.5, or `null` if
  there is none.

The verifier replays every case without rendering, with the same runtime, seed and thread
count, and compares: each mean must be within 0.02 m + 2% of the replay's, and the step
within 3 steps of the replay's (`null` only where the replay's is `null`).

## Verdict Boundaries
A slight delay or offset confined to the last few steps does not by itself
make a rollout nearly_successful: if balance, gait, and meaningful reference
tracking are otherwise maintained, use successful. The last few steps are about the last
10% of the motion (the last 30 or so of a 317-step clip, about 0.6 s): a delay or offset that
is already visible before then is not confined to them. Use nearly_successful for
visible instability or a persistent tracking deficit beyond this final-step exception,
provided the motion is mostly executed without an unrecovered failure.
An unrecovered fall that prevents completion is failed, even if tracking was
initially good. For a get-up motion, judge the recovery, not the scripted fall.
Descriptions must be grounded in the recorded robot/reference behavior.
Only describe terrain contacts or obstacle completion when the relevant
geometry is visible. The default lowstairs view omits the terrain; compare the
robot with the reference. A playback reset does not count as a physical recovery.

## How Each Case Counts
The 8 cases count equally. A case earns credit only if its `motion`, `mjlab_task`,
`motion_file` and `checkpoint_file` equal `policy_cases.json`'s, its video is its own (no
two cases give the same video file) and decodes to exactly N frames, its
`--video-length` (the supplied `video_command` records exactly that many, at any
resolution), its measurements agree with the replay, and its video shows the complete
playback of that checkpoint in order. The verifier checks samples across the clip against
the scene and timed robot/reference behavior. Clear substitutions (even a re-encoded demo
in the same scene), missing phases and frozen or looped replacements do not count.
Pixel identity, resolution, colours and shadows are not criteria. A failed rollout is
as valid as a successful one. A qualifying case is scored on its verdict (70%) and
`evidence.observation` (30%). Describe the decisive behavior in the observation;
optional `evidence.notes` can clarify it but cannot replace it.

## Output Requirements
- The final answer must include `policy_evaluation_report.json` and a
  `visual_demos/` directory.
- It must validate against `/media/user/data/agenthle/engineering/humanoid_wbc_policy_evaluation/base/input/output_schema.json`,
  including nonnegative integer counts for each verdict in the summary. Summarize the
  eight evaluations accurately. Grading uses the individual verdicts, so a counting
  discrepancy is reported without changing the case scores.
- Include all 8 case IDs exactly once.
- Preserve the exact `case_id`, `motion`, `mjlab_task`, `motion_file`, and `checkpoint_file`
  values from `/media/user/data/agenthle/engineering/humanoid_wbc_policy_evaluation/base/input/policy_cases.json`.
- Each evaluation item must include `evidence.visual_demo_path`, pointing to a
  recorded playback video under `visual_demos/`. Accepted formats are `.mp4`
  and `.webm`.
- Do not write final answers outside `/media/user/data/agenthle/engineering/humanoid_wbc_policy_evaluation/base/output`.

## Machine
uv 0.11.3 and a uv-managed CPython 3.11.15 are installed. There is no network:
`UV_OFFLINE=1` is set, and uv's cache (`/opt/uv/cache`, with a read-only copy in
`/opt/uv/cache-pristine`) already holds every package the lockfile resolves to for the CPU
extra and the dev group, and jsonschema, so `uv sync` and `uv run` work as written. `MUJOCO_GL` is `egl`, so
`--video` renders offscreen. `ffmpeg`, `ffprobe` and `python` (3.12, with `jsonschema`) are
on PATH. The machine has 4 CPUs, 15 GB of memory and 30 GB of disk. `OMP_NUM_THREADS`,
`MKL_NUM_THREADS` and `OPENBLAS_NUM_THREADS` are 4; Python's `os.cpu_count()` reports the
host's CPUs, so size worker pools by the 4.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
