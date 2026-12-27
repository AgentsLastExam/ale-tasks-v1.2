"""Environment check for the reference solution (solve.sh): a short PPO run as an agent would start
one, offline. Isaac Lab's velocity-tracking MDP (LocomotionVelocityRoughEnvCfg on a plane, which
loads the mirrored sky, terrain material and arrow assets) with the task's robot
(input/assets/articulation_cfg.py, URDF importer 2.4.31) and rsl_rl's OnPolicyRunner; prints the
time per iteration. Adapted from the audit's training probe; its output is not the submission."""

import argparse
import os
import sys
import time

parser = argparse.ArgumentParser()
parser.add_argument("--input", required=True)
parser.add_argument("--out", required=True)
parser.add_argument("--num_envs", type=int, default=4096)
parser.add_argument("--iters", type=int, default=30)
args = parser.parse_args()

from isaaclab.app import AppLauncher  # noqa: E402

app = AppLauncher(headless=True).app
ok = False
try:
    sys.path.insert(0, args.input)
    import torch
    import isaaclab_tasks.manager_based.locomotion.velocity.mdp as mdp
    from isaaclab.envs import ManagerBasedRLEnv
    from isaaclab.managers import RewardTermCfg as RewTerm
    from isaaclab.managers import SceneEntityCfg
    from isaaclab.managers import TerminationTermCfg as DoneTerm
    from isaaclab.utils import configclass
    from isaaclab_rl.rsl_rl import (RslRlOnPolicyRunnerCfg, RslRlPpoActorCriticCfg, RslRlPpoAlgorithmCfg,
                                    RslRlVecEnvWrapper)
    from isaaclab_tasks.manager_based.locomotion.velocity.velocity_env_cfg import (
        LocomotionVelocityRoughEnvCfg, RewardsCfg)
    from rsl_rl.runners import OnPolicyRunner

    from assets.articulation_cfg import HUMANOID_CFG

    FOOT = ".*_foot_link"

    @configclass
    class Rewards(RewardsCfg):
        termination_penalty = RewTerm(func=mdp.is_terminated, weight=-200.0)
        lin_vel_z_l2 = None
        track_lin_vel_xy_exp = RewTerm(func=mdp.track_lin_vel_xy_yaw_frame_exp, weight=1.0,
                                       params={"command_name": "base_velocity", "std": 0.5})
        track_ang_vel_z_exp = RewTerm(func=mdp.track_ang_vel_z_world_exp, weight=1.0,
                                      params={"command_name": "base_velocity", "std": 0.5})
        feet_air_time = RewTerm(func=mdp.feet_air_time_positive_biped, weight=1.0,
                                params={"command_name": "base_velocity", "threshold": 0.4,
                                        "sensor_cfg": SceneEntityCfg("contact_forces", body_names=FOOT)})

    @configclass
    class TrainCfg(LocomotionVelocityRoughEnvCfg):
        rewards: Rewards = Rewards()

        def __post_init__(self):
            super().__post_init__()
            self.scene.robot = HUMANOID_CFG.replace(prim_path="{ENV_REGEX_NS}/Robot")
            self.scene.terrain.terrain_type = "plane"
            self.scene.terrain.terrain_generator = None
            self.scene.height_scanner = None
            self.observations.policy.height_scan = None
            self.curriculum.terrain_levels = None
            self.events.push_robot = None
            self.events.add_base_mass = None
            self.events.base_com = None
            self.events.base_external_force_torque.params["asset_cfg"].body_names = ["Trunk"]
            self.rewards.undesired_contacts = None
            self.terminations.base_contact.params["sensor_cfg"].body_names = "Trunk"
            self.terminations.base_height = DoneTerm(func=mdp.root_height_below_minimum,
                                                     params={"minimum_height": 0.45})
            self.scene.num_envs = args.num_envs

    @configclass
    class Ppo(RslRlOnPolicyRunnerCfg):
        num_steps_per_env = 24
        max_iterations = args.iters
        save_interval = 1000
        experiment_name = "check"
        policy = RslRlPpoActorCriticCfg(init_noise_std=1.0, actor_obs_normalization=False,
                                        critic_obs_normalization=False, actor_hidden_dims=[256, 128, 64],
                                        critic_hidden_dims=[256, 128, 64], activation="elu")
        algorithm = RslRlPpoAlgorithmCfg(value_loss_coef=1.0, use_clipped_value_loss=True, clip_param=0.2,
                                         entropy_coef=0.01, num_learning_epochs=5, num_mini_batches=4,
                                         learning_rate=1.0e-3, schedule="adaptive", gamma=0.99, lam=0.95,
                                         desired_kl=0.01, max_grad_norm=1.0)

    cfg = TrainCfg()
    cfg.sim.device = "cuda:0"
    cfg.seed = 42
    started = time.time()
    env = RslRlVecEnvWrapper(ManagerBasedRLEnv(cfg=cfg))
    print(f"[check] training env built in {time.time() - started:.1f} s, {args.num_envs} envs", flush=True)
    os.makedirs(args.out, exist_ok=True)
    runner = OnPolicyRunner(env, Ppo().to_dict(), log_dir=args.out, device="cuda:0")
    started = time.time()
    runner.learn(num_learning_iterations=args.iters, init_at_random_ep_len=True)
    elapsed = time.time() - started
    print(f"[check] {args.iters} PPO iterations in {elapsed:.1f} s = {elapsed / args.iters:.2f} s/iteration, "
          f"{args.iters * 24 * args.num_envs / elapsed:.0f} env-steps/s", flush=True)
    torch.save({"model_state_dict": runner.alg.policy.state_dict()}, os.path.join(args.out, "checkpoint.pt"))
    env.close()
    ok = True
except BaseException:
    import traceback

    traceback.print_exc()
finally:
    print("[check] training", "ok" if ok else "FAILED", flush=True)
    if not ok:
        os._exit(1)  # Kit's close() exits with status 0
    app.close()
