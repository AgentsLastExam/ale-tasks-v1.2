"""Headless replay of one case, run by the verifier with the task runtime's Python (3.11 venv).

It mirrors the bundled play.py (with its --seed patch) for a `video_command` without rendering:
the same env and agent configs (play=True), terminations removed (--no-terminations True), the
local motion file, env_cfg.seed with PyTorch fixed at 4 threads, CPU device, the
RslRlVecEnvWrapper, the runner's checkpoint load (strict as the command says) and its
inference policy, and the video loop's
`video_length` iterations of get_observations / policy / env.step. Rendering does not touch the
simulation, so the values equal those of the recorded playback with the same seed.

After each env.step() it reads the motion command's error_anchor_pos metric (environment 0)
and, for the outcome check, the robot's and the reference's anchor heights.

usage: replay.py TASK MOTION_FILE CHECKPOINT_FILE STEPS STRICT(0|1) SEED OUT.json
(run from the extracted mjlab project directory)
"""
import json
import sys
from dataclasses import asdict

task, motion_file, checkpoint_file, steps, strict, seed, out = sys.argv[1:8]
steps, strict, seed = int(steps), bool(int(strict)), int(seed)

import torch  # noqa: E402
import mjlab.tasks  # noqa: E402,F401
from mjlab.envs import ManagerBasedRlEnv  # noqa: E402
from mjlab.rl import MjlabOnPolicyRunner, RslRlVecEnvWrapper  # noqa: E402
from mjlab.tasks.registry import load_env_cfg, load_rl_cfg, load_runner_cls  # noqa: E402
from mjlab.utils.torch import configure_torch_backends  # noqa: E402

configure_torch_backends()
env_cfg = load_env_cfg(task, play=True)
agent_cfg = load_rl_cfg(task)
env_cfg.seed = seed
torch.set_num_threads(4)  # as the patched play.py does whenever --seed is given
env_cfg.terminations = {}
env_cfg.commands["motion"].motion_file = motion_file
env = ManagerBasedRlEnv(cfg=env_cfg, device="cpu", render_mode=None)
command = env.command_manager.get_term("motion")
env = RslRlVecEnvWrapper(env, clip_actions=agent_cfg.clip_actions)
runner_cls = load_runner_cls(task) or MjlabOnPolicyRunner
runner = runner_cls(env, asdict(agent_cfg), device="cpu")
runner.load(checkpoint_file, load_cfg={"actor": True}, strict=strict, map_location="cpu")
policy = runner.get_inference_policy(device="cpu")

error, robot_z, reference_z = [], [], []
for _ in range(steps):
    with torch.no_grad():
        observations = env.get_observations()
        actions = policy(observations)
        env.step(actions)
    error.append(float(command.metrics["error_anchor_pos"][0]))
    robot_z.append(float(command.robot_anchor_pos_w[0, 2]))
    reference_z.append(float(command.anchor_pos_w[0, 2]))

with open(out, "w") as f:
    json.dump({"error_anchor_pos": error, "robot_anchor_z": robot_z, "reference_anchor_z": reference_z,
               "torch_threads": torch.get_num_threads()}, f)
