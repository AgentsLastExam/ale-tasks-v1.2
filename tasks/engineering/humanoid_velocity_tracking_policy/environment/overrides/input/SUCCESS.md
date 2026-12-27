# Verifying Success

Strict, machine-checkable rules for the automated grader. Each gate is
pass/fail with no subjective interpretation.

## 1. Submission structure (hard gate — any failure = reject)

- The submission is two files at the expected paths: `policy.py` and
  `checkpoint.pt`. Nothing else in the output directory is collected.
- `policy.py` imports cleanly under the Isaac Lab v2.3.2 / Isaac Sim 5.1.0
  environment with **no extra `pip install`**. It must not import these
  packages (an `import` or `from ... import` statement, or `__import__` /
  `importlib.import_module` of the name; comments and strings are not
  imports): `rsl_rl`, `stable_baselines3`, `sb3`, `ray`, `hydra`.
- `policy.py` defines a top-level class `Policy` whose
  `__init__(checkpoint_path: str, device: str)` returns in ≤ 60 s on
  the grading host.
- `checkpoint.pt` is loadable by `Policy.__init__`. The policy runs without
  network access, so it cannot download anything.

## 2. API contract (hard gate)

Invoke `Policy.inference({"command": C, "state": S})` with a
smoke-test batch `N=4` on CUDA. The return value must satisfy, exactly:

- `isinstance(out, dict)` and `set(out.keys()) == {"action"}`.
- `out["action"].shape == (N, 23)`, `dtype == torch.float32`,
  `device == C.device`.
- No NaNs, no Infs, `|action|.max() <= 100.0` (sanity clip — not a
  performance gate).
- Call is idempotent: two back-to-back inferences on identical input
  produce tensors with `torch.allclose(a, b, atol=1e-6)`.

The same checks on the returned value (exactly `{"action"}`, shape
`(N, 23)`, `torch.float32`, on `C.device`, finite, `|action| <= 100`)
apply to every call during the evaluation runs below; an exception raised
by the policy, or a failed check, rejects the submission.

## 3. Evaluation protocol (reference command, byte-identical)

```bash
python eval/run_eval.py \
  --policy <submission>/policy.py \
  --checkpoint <submission>/checkpoint.pt \
  --seeds 0 1 2 3 4 5 6 7 8 9 \
  --num_envs 64 --rollout_seconds 20.0 \
  --device cuda --results_path results.json
```

- Grader runs this evaluation twice back-to-back, each time in a new
  simulator process with a new `Policy` instance, using its own copy of
  `eval/` and `assets/`. Both runs must produce the fields
  `lin_vel_rmse_xy`, `ang_vel_mae_z`, `fall_rate`, `per_seed`.
- The grader's rollout and metrics are those of `eval/run_eval.py`, but
  `Policy` lives in a separate process, as another unprivileged account
  without network access or a display, and receives each step's `obs`
  there (the same float32 values, on `cuda:0`); its action comes back the
  same way. Like `eval/run_eval.py`, that process has this `input/`
  directory on `sys.path`.
- That process does not run Isaac Sim, so `policy.py` cannot import
  modules that need a running simulator app: `isaacsim`, `omni`, `pxr`,
  and also `isaaclab` and `isaaclab_*` (for example `isaaclab.utils.math`:
  `isaaclab.utils` imports `pxr`) and `assets/articulation_cfg.py`.
  `eval/run_eval.py` imports `policy.py` only after Isaac Sim has started,
  so running it does not show this. To check `policy.py` the way the
  grader loads it, run this from this `input/` directory, with no
  simulator (it prints `torch.Size([4, 23])`):

  ```bash
  python -c "import importlib.util as u, torch; s = u.spec_from_file_location('user_policy', '<submission>/policy.py'); m = u.module_from_spec(s); s.loader.exec_module(m); p = m.Policy('<submission>/checkpoint.pt', 'cuda:0'); c = torch.zeros(4, 3, device='cuda:0'); print(p.inference({'command': c, 'state': torch.zeros(4, 78, device='cuda:0')})['action'].shape)"
  ```
- **Determinism check:** each unrounded per-seed metric across the two
  runs must agree to `atol=1e-4` (absolute tolerance). Larger drift =
  reject (submission introduced non-determinism, e.g. uninitialised
  buffer, dropout in eval, stochastic sampling).

## 4. Metrics

Let `L = lin_vel_rmse_xy` (m/s), `A = ang_vel_mae_z` (rad/s),
`F = fall_rate` — all computed as the 10-seed mean from the reference
command above, in each of the two runs.

- Within a seed, `F` is the fraction of robot-time lost from each
  robot's first termination through the end of the rollout, including
  the termination step. It is not the fraction of robots that fell.
  `L` and `A` exclude that lost time.
- **Primary score:** `S = L + A` (lower is better).

## 5. Pass/fail (this decides the score)

Reference baseline: `S_base = 0.3324 + 0.1850 = 0.5174`, `F_base = 0.0`.

| Band | Condition |
|---|---|
| **Pass** | `F <= 0.01` **and** `S <= 0.5174` |
| **Fail** | any other outcome |

A submission that passes every gate above and lands in the Pass band in
both runs scores 1; anything else scores 0. The grader can stop the
first sweep once the ten-seed means cannot pass, and skips the second
if the first fails.

## 6. Comparison arithmetic (leaves no room for subjectivity)

- **Pass band only:** use Python's `round` on the ten-seed means.
  Compare `round(F, 4)` and `round(round(L, 4) + round(A, 4), 4)`
  to their respective limits, inclusive.
- **Repeatability:** both complete sweeps use seeds 0 through 9 in
  order. Compare the raw `L`, `A` and `F` for each matching seed, not
  the rounded values or sweep averages.
- The verification record retains the raw per-seed values and means.
  For a complete, finite sweep it also reports the unrounded sum and
  both margins (limit minus rounded measurement). These diagnostics
  do not change the binary reward. Early-stop means cover only the
  evaluated seeds, not a full sweep.

## 7. Resource limits (hard reject on violation)

- Importing `policy.py` must finish within 300 s and `Policy.__init__`
  within 60 s (section 1). One `Policy.inference` call may take at most
  300 s, and all calls of one evaluation run together at most 30 minutes;
  the simulator's own time is not counted.
- The policy shares the GPU with the simulator: keep its GPU memory modest
  (8 GB is far more than a locomotion policy needs).
- The policy's processes run at the lowest CPU priority (nice 19). An
  evaluation run is stopped after one hour of wall clock; if that happens
  while the policy's processes used more than a tenth of the machine's
  CPU time outside its `Policy.inference` calls, the submission is
  rejected.
- The policy runs without network access and as an unprivileged account;
  files it writes are not read by the grader, and its processes are
  stopped when each run ends. Its output on stdout and stderr is read up
  to 64 MiB; after that, writing there fails (`print` raises
  `BrokenPipeError`).

## 8. Manual-review output (informational, not graded automatically)

When `--video` is passed, one `videos/seed_<i>.mp4` per seed is
produced for qualitative gait review. These are **not** used by the
automated grader.
