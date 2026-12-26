# Humanoid Whole-Body-Control Policy Evaluation

Evaluate the 8 Unitree G1 motion-tracking policy cases listed in
`policy_cases.json`. The required motion files and policy checkpoints are
provided locally in `input/runtime_env/motions-1.zip` and
`input/runtime_env/policies.zip`; do not log in to W&B and do not fetch private
W&B artifacts.

Each case requires its own complete, ordered recording of the assigned checkpoint,
even when checkpoints share a scene and reference motion, plus its anchor tracking error
measurements (defined in the task instruction), a classification and an
observation description. The classification definitions are:

- `failed`: the robot has an unrecovered fall, slides away, or otherwise cannot
  complete the intended motion in a meaningful way. This includes a fall after
  initially good tracking. For a get-up motion, failure to recover is decisive;
  the scripted initial fall is not itself a failure.
- `successful`: the robot executes the motion with stable balance and close
  reference tracking, allowing a slight delay or offset in the final few steps
  (about the last 10% of the motion) that does not disrupt the gait or
  completion of the motion.
- `nearly_successful`: the robot mostly executes the motion without the
  unrecovered failure above, but shows visible instability or a persistent
  tracking deficit beyond the permitted final-step exception.

Descriptions must be grounded in the recorded robot/reference behavior.
Only describe terrain contacts or obstacle completion when the relevant
geometry is visible. The default lowstairs view omits the terrain; compare the
robot with the reference. A playback reset does not count as a physical recovery.
State the decisive behavior in `evidence.observation`; optional `evidence.notes`
can clarify timing or scale but cannot replace the observation.

Evaluate the bundled playback, not the policy's original training setup. The
legacy loader for cases 01–03 does not restore separate observation-normalization
state. In case 02 the motion's body ordering puts the nominal reference anchor
near foot height at the start. Keep the loader, motion order and metric as given.
Interpret the measurements alongside the recording rather than inferring a fall,
recovery or training history from anchor error alone.

Run `uv sync --python 3.11 --extra cpu --no-dev --locked` from the extracted
mjlab project before using the listed commands. The included lockfile pins the
validated Linux CPU runtime. Every command passes `--seed 28` to the bundled
`play.py`, whose only change from mjlab 1.1.1 is that option (it sets the
environment seed and fixes PyTorch at 4 threads), so each playback is
reproducible. The command paths in
`policy_cases.json` are relative paths after extracting
`motions-1.zip` and `policies.zip` into the mjlab working directory. If you
extract them elsewhere, replace only the file paths with your local extracted
paths while preserving the other command flags.

The longest case uses 640x360 video to keep the runtime's in-memory frame
buffer within the machine's memory budget. It still records the complete motion;
shorter cases use 1280x720.

Write one JSON file named `policy_evaluation_report.json` in the runtime output
directory, plus a `visual_demos/` directory containing one `.mp4` or `.webm`
playback video per case. The file must validate against `output_schema.json`.
