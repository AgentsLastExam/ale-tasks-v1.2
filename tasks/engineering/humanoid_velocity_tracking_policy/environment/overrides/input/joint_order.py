"""Check and print the joint layout in a disposable evaluation environment."""

import os
import traceback


def check_joint_order(env, expected_names):
    import torch

    robot = env.scene["robot"]
    names = list(robot.joint_names)
    if len(names) != 23 or len(set(names)) != 23 or set(names) != set(expected_names):
        raise ValueError(f"unexpected articulation joints: {names}")

    default = robot.data.default_joint_pos
    offsets = torch.arange(1, 24, device=default.device, dtype=default.dtype) / 1024
    offsets = offsets.expand_as(default)
    velocity = -offsets
    action = offsets + 0.0625
    robot.write_joint_state_to_sim(default + offsets, velocity)
    env.action_manager.process_action(action)
    env.action_manager.apply_action()
    state = env.observation_manager.compute_group("policy")
    if state.shape != (default.shape[0], 78):
        raise ValueError(f"unexpected policy observation shape: {state.shape}")

    for label, actual, expected in (
        ("joint_pos_rel", state[:, 9:32], offsets),
        ("joint_vel", state[:, 32:55], velocity),
        ("last_action", state[:, 55:78], action),
        ("joint position target", robot.data.joint_pos_target, default + 0.5 * action),
    ):
        if not torch.allclose(actual, expected, rtol=0, atol=1e-6):
            raise ValueError(f"{label} does not match the documented articulation layout")
    return names


def main():
    from isaaclab.app import AppLauncher

    launcher = AppLauncher(headless=True, enable_cameras=False)
    try:
        import torch

        from assets.articulation_cfg import _DEFAULT_JOINT_POS
        from eval.run_eval import _build_env

        torch.cuda.set_device("cuda:0")
        env = _build_env(num_envs=64, rollout_seconds=20.0, device="cuda:0", render_rgb=False, seed=0)
        env.reset(seed=0)
        names = check_joint_order(env, _DEFAULT_JOINT_POS)
        env.close()
        print("action  joint_pos_rel  joint_vel  last_action  joint_name")
        for index, name in enumerate(names):
            print(f"{index:6}  {9 + index:13}  {32 + index:9}  {55 + index:11}  {name}")
        print("[check] joint layout verified", flush=True)
    except Exception:
        traceback.print_exc()
        os._exit(1)
    launcher.app.close()


if __name__ == "__main__":
    main()
