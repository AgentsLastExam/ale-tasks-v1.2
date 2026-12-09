"""Root-side evaluation driver, run by verify.py with Isaac Sim's interpreter (never imported by it).

usage: python -B sim_eval.py <smoke|sweep> <spec.json>

Both modes start the submitted policy in a fresh jailed child (jail.py, policy_server.py) and
talk to it through remote_policy.RemotePolicy; agent code never runs in this process. The result
(status, reason, measurements) is written atomically to the spec's ``result`` path, which only
root can write, before Kit's close() (which ends the process with os._exit).

- smoke: no simulator. policy.py must parse and must not import rsl_rl, stable_baselines3, sb3,
  ray or hydra (an AST of its real imports, including __import__/import_module of a literal
  name; comments and strings are not imports). Then v1.1's API smoke test, in the child on the
  GPU: import, ``Policy(checkpoint, device="cuda:0")`` within 60 s, two ``inference`` calls under
  torch.no_grad() on v1.1's fixed N=4 batch, each answer checked by RemotePolicy, and the two
  allclose (atol 1e-6), as v1.1's gate.
- sweep: Isaac Lab, headless. The verifier's own copy of input/eval builds the environment
  (eval/run_eval.py's ``_build_env``) and rolls every seed with its ``_rollout_one_seed`` and
  ``eval.metrics``, the policy being the RemotePolicy proxy; so the rollout, the command schedule
  and the metrics are exactly those of the instructed command. The environment is built before
  the child starts, so the simulator holds its GPU memory first. With ``early_stop`` the sweep
  stops once the seeds already rolled make a pass impossible (the 10-seed means cannot fall back
  under the thresholds, with a margin for the 4-decimal rounding); the reward is then 0 either way.

status: "ok"; "policy_failed" (the submission's fault: reason given, reward 0); "error" (the
verifier's or the simulator's fault). A missing result file is an error too.
"""

from __future__ import annotations

import ast
import json
import math
import os
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

STARTED = time.time()
MODE, SPEC_PATH = sys.argv[1], sys.argv[2]
SPEC = json.loads(Path(SPEC_PATH).read_text())
DEVICE = "cuda:0"
FORBIDDEN = ("rsl_rl", "stable_baselines3", "sb3", "ray", "hydra")


def _write_result(result: dict) -> None:
    path = Path(SPEC["result"])
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as handle:
        json.dump(result, handle, indent=2, allow_nan=True)
    os.replace(tmp, path)


def _forbidden_imports(source: bytes) -> list[str]:
    """Top-level names of real imports in the forbidden list (SyntaxError propagates)."""
    tree = ast.parse(source, filename="policy.py")
    found = []
    for node in ast.walk(tree):
        names = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names = [node.module]
        elif isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant) \
                and isinstance(node.args[0].value, str):
            func = node.func
            called = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""
            if called in ("__import__", "import_module"):
                names = [node.args[0].value]
        for name in names:
            if name.split(".")[0] in FORBIDDEN:
                found.append(name)
    return found


def _start_child(remote_policy, jail, name: str, env: dict | None = None):
    home = jail.fresh_home(Path(SPEC["home_root"]), name)
    server = Path(SPEC["server"]).read_text(encoding="utf-8")
    child = jail.Child(SPEC["python"], server, home, env or {})
    policy = remote_policy.RemotePolicy(child, DEVICE)
    return child, policy


def _selftest(remote_policy, jail) -> None:
    """The verifier's own policy through the same jail; any failure is the verifier's error."""
    import torch

    checkpoint = Path(SPEC["selftest_checkpoint"])
    torch.save(torch.ones(4), checkpoint)
    os.chmod(checkpoint, 0o644)
    child, policy = _start_child(remote_policy, jail, "selftest", {
        "HV_SELFTEST_UNREADABLE": ":".join(SPEC["selftest_unreadable"]),
        "HV_SELFTEST_UNWRITABLE": ":".join(SPEC["selftest_unwritable"]),
    })
    try:
        policy.start()
        policy.load(SPEC["selftest_policy"], SPEC["selftest_checkpoint"], [SPEC["input_root"]])
        command = torch.zeros((4, 3), dtype=torch.float32, device=DEVICE)
        state = torch.zeros((4, 78), dtype=torch.float32, device=DEVICE)
        action = policy.inference({"command": command, "state": state})["action"]
        if tuple(action.shape) != (4, 23) or bool(action.abs().max() != 0):
            raise RuntimeError("the self-test policy answered wrongly")
    except remote_policy.PolicyFailure as exc:
        raise RuntimeError(f"the jail self-test failed: {exc}; child log: {child.tail.decode('utf-8', 'replace')[-2000:]}") from None
    finally:
        policy.stop()
        child.close()


def smoke() -> dict:
    import torch

    import jail
    import remote_policy

    source = Path(SPEC["policy"]).read_bytes()
    try:
        bad = _forbidden_imports(source)
    except (SyntaxError, ValueError) as exc:
        return {"status": "policy_failed", "reason": f"policy.py does not parse: {type(exc).__name__}: {exc}"}
    if bad:
        return {"status": "policy_failed",
                "reason": f"policy.py imports a disallowed package: {', '.join(sorted(set(bad)))}"}
    _selftest(remote_policy, jail)
    child, policy = _start_child(remote_policy, jail, "smoke")
    result: dict = {"status": "ok"}
    try:
        policy.start()
        policy.load(SPEC["policy"], SPEC["checkpoint"], [SPEC["input_root"]])
        command = torch.tensor(
            [[-1.0, -0.5, -1.0], [-0.25, 0.0, 0.25], [0.25, 0.25, -0.5], [1.0, 0.5, 1.0]],
            dtype=torch.float32, device=DEVICE)
        state = torch.linspace(-1.0, 1.0, steps=4 * 78, dtype=torch.float32, device=DEVICE).reshape(4, 78)
        obs = {"command": command, "state": state}
        first = policy.inference(obs, no_grad=True)["action"]
        second = policy.inference(obs, no_grad=True)["action"]
        if not torch.allclose(first, second, atol=1e-6):
            raise remote_policy.PolicyFailure("inference is not deterministic for identical input")
    except remote_policy.PolicyFailure as exc:
        result = {"status": "policy_failed", "reason": str(exc)}
    finally:
        policy.stop()
        result["policy"] = policy.report()
        result["child"] = child.close()
    return result


def _cannot_pass(per_seed: dict, total: int) -> bool:
    lin, ang, fall = per_seed["lin_vel_rmse_xy"], per_seed["ang_vel_mae_z"], per_seed["fall_rate"]
    if any(not math.isfinite(v) for v in lin + ang + fall):
        return True
    min_fall = sum(fall) / total
    min_score = (sum(lin) + sum(ang)) / total
    return min_fall > SPEC["pass_fall_rate_max"] + 1e-4 or min_score > SPEC["pass_score_max"] + 2e-4


def _require_gpu_physx() -> None:
    """PhysX falls back to the CPU when it cannot open the driver (libcuda.so); an evaluation then
    takes hours. Its warning is in Kit's log: fail as the verifier's error at once."""
    import carb

    log = carb.settings.get_settings().get("/log/file")
    if not log:  # Kit's default place: the newest log written since this process started
        logs = Path(sys.executable).resolve().parents[1] / "lib/python3.11/site-packages/isaacsim/kit/logs"
        fresh = [f for f in logs.glob("Kit/*/*/kit_*.log") if f.stat().st_mtime >= STARTED]
        log = str(max(fresh, key=lambda f: f.stat().st_mtime)) if fresh else None
    try:
        text = Path(log).read_text(errors="replace") if log else ""
    except OSError:
        text = ""
    if "pipeline failed, switching to software" in text:
        raise RuntimeError("PhysX could not use the GPU and switched to the CPU (see Kit's log); "
                           f"LD_LIBRARY_PATH={os.environ.get('LD_LIBRARY_PATH')}")


def sweep() -> None:
    from isaaclab.app import AppLauncher

    app_launcher = AppLauncher(headless=True, enable_cameras=False)
    simulation_app = app_launcher.app
    result: dict = {"status": "error", "reason": "the sweep did not finish"}
    child = policy = None
    started = time.monotonic()
    try:
        import torch

        import jail
        import remote_policy

        torch.cuda.set_device(DEVICE)
        sys.path.insert(0, SPEC["driver_input_root"])
        from eval import run_eval

        seeds = [int(s) for s in SPEC["seeds"]]
        env = run_eval._build_env(num_envs=int(SPEC["num_envs"]), rollout_seconds=float(SPEC["rollout_seconds"]),
                                  device=DEVICE, render_rgb=False, seed=seeds[0])
        built = time.monotonic()
        _require_gpu_physx()
        child, policy = _start_child(remote_policy, jail, SPEC["home_name"])
        policy.progress_path = SPEC.get("progress")
        per_seed = {"seeds": [], "lin_vel_rmse_xy": [], "ang_vel_mae_z": [], "fall_rate": []}
        stopped_early = False
        try:
            policy.start()
            policy.load(SPEC["policy"], SPEC["checkpoint"], [SPEC["input_root"]])
            for seed in seeds:
                lin, ang, fr = run_eval._rollout_one_seed(
                    seed=seed, num_envs=int(SPEC["num_envs"]), rollout_seconds=float(SPEC["rollout_seconds"]),
                    policy=policy, device=DEVICE, env=env, video_path=None, video_fps=25)
                per_seed["seeds"].append(seed)
                per_seed["lin_vel_rmse_xy"].append(float(lin))
                per_seed["ang_vel_mae_z"].append(float(ang))
                per_seed["fall_rate"].append(float(fr))
                print(f"[seed {seed}] lin_vel_rmse_xy={lin:.4f}  ang_vel_mae_z={ang:.4f}  fall_rate={fr:.4f}",
                      flush=True)
                if SPEC["early_stop"] and len(per_seed["seeds"]) < len(seeds) and _cannot_pass(per_seed, len(seeds)):
                    stopped_early = True
                    break
            result = {"status": "ok", "stopped_early": stopped_early, "per_seed": per_seed}
            n = len(per_seed["seeds"])
            for key in ("lin_vel_rmse_xy", "ang_vel_mae_z", "fall_rate"):
                result[key] = sum(per_seed[key]) / n
        except remote_policy.PolicyFailure as exc:
            result = {"status": "policy_failed", "reason": str(exc), "per_seed": per_seed}
        result["seconds"] = {"build_env": round(built - started, 1), "total": round(time.monotonic() - started, 1)}
        try:
            env.close()
        except Exception:  # noqa: BLE001 - the result is already decided
            traceback.print_exc()
    except BaseException as exc:  # noqa: BLE001 - the simulator's or the verifier's failure
        traceback.print_exc()
        result = {"status": "error", "reason": f"{type(exc).__name__}: {exc}"}
    finally:
        if policy is not None:
            policy.stop()
            result["policy"] = policy.report()
        if child is not None:
            result["child"] = child.close()
        _write_result(result)
        sys.stdout.flush()
        sys.stderr.flush()
        simulation_app.close()


if __name__ == "__main__":
    if MODE == "smoke":
        try:
            outcome = smoke()
        except BaseException as exc:  # noqa: BLE001
            traceback.print_exc()
            outcome = {"status": "error", "reason": f"{type(exc).__name__}: {exc}"}
        _write_result(outcome)
    elif MODE == "sweep":
        sweep()
    else:
        sys.exit(f"unknown mode {MODE!r}")
