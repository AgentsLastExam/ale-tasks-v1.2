# Humanoid Velocity Tracking Policy

Train or otherwise produce an Isaac Lab policy submission for the provided
humanoid locomotion evaluation environment.

## Agent-visible files

- `assets/`: fixed humanoid URDF, meshes, and Isaac Lab articulation config.
- `eval/`: fixed evaluation environment and `run_eval.py` entry point.
- `PROPRIO_SPEC.md`: state slices and joint-action ordering. Run `python joint_order.py`
  here to print the live evaluation indices; do not use XML declaration order.
- `SUCCESS.md`: hard gates, metrics, thresholds, and reference command.
- `submission_template/`: starter `policy.py` and placeholder `checkpoint.pt`.

## Required output

Write these two files under the runtime output directory
(`/media/user/data/agenthle/engineering/humanoid_velocity_tracking_policy/base/output`):

```text
policy.py
checkpoint.pt
```

`policy.py` must define a top-level `Policy` class with constructor
`Policy(checkpoint_path: str, device: str)` and method
`inference(obs: dict[str, torch.Tensor]) -> dict[str, torch.Tensor]`.
For a batch size `N`, `obs["command"]` has shape `(N, 3)`, `obs["state"]`
has shape `(N, 78)`, and the returned `action` tensor must have shape
`(N, 23)`.

## Evaluation command

The grader runs:

```bash
python eval/run_eval.py   --policy <submission>/policy.py   --checkpoint <submission>/checkpoint.pt   --seeds 0 1 2 3 4 5 6 7 8 9   --num_envs 64 --rollout_seconds 20.0   --device cuda --results_path results.json
```

See `SUCCESS.md` for deterministic API gates, metric definitions, pass bands,
and resource limits.

## Notes

Use only the files present in this `input/` tree and write the required two
submission files to the runtime output directory. Do not assume any additional
policy or checkpoint files are available during solving.
