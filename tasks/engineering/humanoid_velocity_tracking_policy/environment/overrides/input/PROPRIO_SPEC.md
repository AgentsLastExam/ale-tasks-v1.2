# Proprioceptive State Vector Spec

`Policy.inference` receives `obs["state"]` of shape `(N, 78)` and a
separate `obs["command"]` of shape `(N, 3)` with columns `[vx, vy, omega]`
(m/s, m/s, rad/s). If you combine these inputs, use the order your
controller expects. The reference training order inserts the command
after `projected_gravity`, at state offset 9.

| State slice | Term | Dim | Units / frame |
|---|---|---:|---|
| `[0:3]` | `base_lin_vel` | 3 | m/s, base frame (`Trunk`) |
| `[3:6]` | `base_ang_vel` | 3 | rad/s, base frame |
| `[6:9]` | `projected_gravity` | 3 | Unit gravity vector in base frame (z ≈ −1 upright) |
| `[9:32]` | `joint_pos_rel` | 23 | rad, position minus default |
| `[32:55]` | `joint_vel` | 23 | rad/s, velocity minus default (zero) |
| `[55:78]` | `last_action` | 23 | Previous raw policy output, before scaling and offset |

## Joint ordering

The authoritative order is `env.scene["robot"].joint_names` in the
**running evaluation environment**. For zero-based joint index `j`,
`state[:, 9+j]`, `state[:, 32+j]`, `state[:, 55+j]` and `action[:, j]`
all refer to `joint_names[j]`. The position target for this joint is
`q_default[j] + 0.5 * action[:, j]`.

Do not infer indices from XML declaration order, a tree traversal or
the order of the default-pose dictionary. This rule supersedes the
“URDF order” comments in `eval/env_cfg.py` and `eval/policy_base.py`.

To print the joint names alongside their action and state indices, run
this optional command from `input/`:

```bash
python joint_order.py
```

It opens a separate headless evaluation environment and checks the three
state slices and the action-to-target mapping with distinct values for
each joint before printing the table. No checkpoint is needed. If you
use another simulator or a different joint order, map by name when
preparing your policy. The submitted `Policy` receives tensors, not the
live environment; it must not depend on this helper at inference time.

## Notes

- Default angles are specified by name in
  `assets/articulation_cfg.py:_DEFAULT_JOINT_POS` (shoulder roll ±1.3,
  shoulder pitch 0.2, elbow yaw ±0.5, hip pitch −0.20, knee pitch 0.40,
  ankle pitch −0.25, all others 0).
- The baseline training environment adds uniform noise to proprioception;
  the evaluation environment disables it. Only one observation step is
  provided. If your controller uses history, keep it inside the policy.
