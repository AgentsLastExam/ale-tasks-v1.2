You are evaluating whole-body-control policy rollouts for a Unitree G1 humanoid in mjlab.

## Variant
`base`: 8 humanoid whole-body-control policy evaluation cases

## Input Files
- Task brief: `/home/user/humanoid_wbc_policy_evaluation/base/input/task_brief.md`
- Policy case list: `/home/user/humanoid_wbc_policy_evaluation/base/input/policy_cases.json`
- Required JSON output schema: `/home/user/humanoid_wbc_policy_evaluation/base/input/output_schema.json`
- mjlab runtime archive and exported package list: `/home/user/humanoid_wbc_policy_evaluation/base/input/runtime_env`
- Motion and checkpoint archives: `/home/user/humanoid_wbc_policy_evaluation/base/input/runtime_env/motions-1.zip`
  and `/home/user/humanoid_wbc_policy_evaluation/base/input/runtime_env/policies.zip`

## What You Must Do
1. Inspect the 8 policy cases in `/home/user/humanoid_wbc_policy_evaluation/base/input/policy_cases.json`.
2. Extract `mjlab.zip`, inspect its project metadata and the exported package
   list, and create a task-local mjlab environment with Python 3.11 using
   `uv sync --python 3.11 --extra cpu --no-dev --locked`. The included lockfile
   pins the validated Linux CPU runtime. Then run mjlab playback using the arguments from
   each listed `play_command` or `video_command` to observe each policy against
   its reference motion. The commands use mjlab's CPU extra and explicit
   `--device cpu` playback option. Motion files and policy checkpoints are
   staged under `/home/user/humanoid_wbc_policy_evaluation/base/input/runtime_env`.
3. For each case, save a visible motion demo artifact. The supplied
   `video_command` adds mjlab's existing `--video` flag; mjlab writes those
   videos under the run/checkpoint log directory, so copy or rename the
   recorded artifact into `/home/user/humanoid_wbc_policy_evaluation/base/output/visual_demos`.
4. Classify every case as exactly one of `successful`, `nearly_successful`, or
   `failed`, using the definitions in `/home/user/humanoid_wbc_policy_evaluation/base/input/task_brief.md`.
5. Save the final JSON report at `/home/user/humanoid_wbc_policy_evaluation/base/output/policy_evaluation_report.json` and one visible motion
   demo artifact per case under `/home/user/humanoid_wbc_policy_evaluation/base/output/visual_demos`.

## Verdict Boundaries
A slight delay or offset confined to the last few steps does not by itself
make a rollout nearly_successful: if balance, gait, and meaningful reference
tracking are otherwise maintained, use successful. Use nearly_successful for
visible instability or a persistent tracking deficit beyond this final-step exception,
provided the motion is mostly executed without an unrecovered failure.
An unrecovered fall that prevents completion is failed, even if tracking was
initially good. For a get-up motion, judge the recovery, not the scripted fall.
Descriptions must be grounded in the recorded robot/reference behavior.
Only describe terrain contacts or obstacle completion when the relevant
geometry is visible. A playback reset does not count as a physical recovery.

## Output Requirements
- The final answer must include `policy_evaluation_report.json` and a
  `visual_demos/` directory.
- It must validate against `/home/user/humanoid_wbc_policy_evaluation/base/input/output_schema.json`.
- Include all 8 case IDs exactly once.
- Preserve the exact `case_id`, `motion`, `mjlab_task`, `motion_file`, and `checkpoint_file`
  values from `/home/user/humanoid_wbc_policy_evaluation/base/input/policy_cases.json`.
- Each evaluation item must include `evidence.visual_demo_path`, pointing to a
  recorded playback video under `visual_demos/`. Accepted formats are `.mp4`
  and `.webm`.
- Do not write final answers outside `/home/user/humanoid_wbc_policy_evaluation/base/output`.
