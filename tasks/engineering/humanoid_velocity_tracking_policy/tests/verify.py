"""Score the submitted output/policy.py + output/checkpoint.pt with two Isaac Lab sweeps.

This separate verifier runs on the Task's own image, on a fresh GPU Sandbox, so Isaac Sim, Isaac
Lab and their Python are the image's originals; the evaluator code (eval/) and the robot
(assets/) come from this stage directory (assets/input, v1.1's input/eval and input/assets),
never from the agent. ALE restores only the two declared artifacts; anything else the agent left
in output/ never reaches this machine.

1. The two files are read without following links (regular files only) and staged as root-owned
   copies; a missing one scores 0.
2. ``sim_eval.py smoke`` (Isaac's interpreter, no simulator): the jail self-test with the
   verifier's own policy, then policy.py's imports (an AST: rsl_rl, stable_baselines3, sb3, ray
   and hydra are disallowed, as SUCCESS.md section 1 says), then v1.1's API smoke test on the GPU,
   in a fresh jailed child (jail.py).
3. ``sim_eval.py sweep`` twice, each a new Isaac Sim process with a new jailed child holding a
   new Policy: the instructed command's 10 seeds x 64 envs x 20 s, computed by this stage
   directory's eval/ code, with the policy answering over a pipe (remote_policy.py checks every
   answer). Sweep 1 stops early once a pass is impossible; sweep 2 runs only after a passing
   sweep 1. Both run on this Sandbox's one GPU.
4. Reward: per-seed lin_vel_rmse_xy, ang_vel_mae_z and fall_rate of the two sweeps agree within
   1e-4 (else 0), and with each sweep's 10-seed means rounded to 4 decimals, F <= 0.01 and
   round(L + A, 4) <= 0.5174 (SUCCESS.md section 5's Pass band, the reference baseline's score)
   in both sweeps gives 1, anything else 0.

Before any process of the policy account starts, the container's desktop is stopped and every
process that is not root's is killed (jail.quiet_container): the base image's X server takes
connections without authentication, and the jail allows AF_UNIX sockets. Isaac Lab's tree and
Kit's data, cache and log directories, which the image gives the agent account `user`, become
root's, since the root simulator imports and reads them. Before each run, what the policy
account left in /tmp, /var/tmp and /dev/shm is removed: the simulator converts the robot into a
predictable directory under /tmp/IsaacLab and would load a planted one. A process of another
account found after any run scores 0.

The submission's failures (an exception, a wrong answer, a limit in remote_policy.py, a crash of
its process, a process of another account after a run) score 0 with the reason. So does a run
that passes its wall-clock limit while the policy's processes used more than CPU_SHARE_MATERIAL
of the machine's CPU time (CPUS x the run's seconds) outside its calls: the policy runs at nice
19, and a run it slows that far is its doing. The verifier's own failures, Isaac Sim not
starting, a missing GPU, a run past its limit without such CPU use, or the jail self-test
failing, raise: no reward is written (an infrastructure error, never a 0).
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import signal
import stat
import subprocess
import sys
import time
from pathlib import Path

from orbit_verify import write

import jail

BASE = Path("/media/user/data/agenthle/engineering/humanoid_velocity_tracking_policy/base")
OUTPUT = BASE / "output"
HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"
ISAAC_PYTHON = "/opt/isaac-python/bin/python3.11"
STAGE = Path("/var/lib/hv-verify")       # readable by the policy account, writable by root only
WORK = Path("/root/hv-verify")            # root's alone: specs, results, the simulator's TMPDIR
SEEDS = list(range(10))
NUM_ENVS = 64
ROLLOUT_SECONDS = 20.0
PASS_SCORE_MAX = 0.5174
PASS_FALL_RATE_MAX = 0.01
DETERMINISM_ATOL = 1e-4
METRICS = ("lin_vel_rmse_xy", "ang_vel_mae_z", "fall_rate")
SMOKE_WALL_LIMIT_S = 1800.0
SWEEP_WALL_LIMIT_S = 3600.0
CPUS = jail.THREADS              # the Sandbox's CPUs (task.toml)
CPU_SHARE_MATERIAL = 0.1         # of CPUS x the run's wall clock, used outside the policy's calls
CPU_SAMPLE_S = 5.0
KIT = Path("/opt/isaac-python/lib/python3.11/site-packages/isaacsim/kit")
ROOT_TREES = (Path("/opt/IsaacLab"), KIT / "data", KIT / "cache", KIT / "logs")
# World-writable directories the root simulator also uses: Isaac Lab converts the robot into
# /tmp/IsaacLab/usd_<second>_<random.randrange(10000) after seeding> and reuses a directory there
# whose .asset_hash matches, so the name is predictable and a planted one would be loaded.
SHARED_TMP = (Path("/tmp"), Path("/var/tmp"), Path("/dev/shm"))


class VerifierError(RuntimeError):
    pass


def _finite(value):
    """JSON-safe copy of a measurement: non-finite numbers become strings."""
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, dict):
        return {k: _finite(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_finite(v) for v in value]
    return value


def _copy_regular(source: Path, target: Path) -> str | None:
    """Copy ``source`` (never through a link, a regular file only) to a root-owned 0644 file;
    returns its sha256, or None when it is missing or not a regular file."""
    try:
        fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError:
        return None
    digest = hashlib.sha256()
    with os.fdopen(fd, "rb") as src:
        if not stat.S_ISREG(os.fstat(src.fileno()).st_mode):
            return None
        out = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
        with os.fdopen(out, "wb") as dst:
            while chunk := src.read(1 << 20):
                digest.update(chunk)
                dst.write(chunk)
    os.chmod(target, 0o644)
    return digest.hexdigest()


def _no_link_on_path(path: Path) -> bool:
    current = Path("/")
    for part in path.parts[1:]:
        current = current / part
        try:
            if stat.S_ISLNK(os.lstat(current).st_mode):
                return False
        except FileNotFoundError:
            return True
    return True


def _fresh_dir(path: Path, mode: int) -> None:
    if os.path.lexists(path):
        shutil.rmtree(path)
    path.mkdir(mode=mode, parents=True)
    os.chmod(path, mode)


def _copy_tree_readable(source: Path, target: Path) -> None:
    shutil.copytree(source, target, symlinks=False)
    for root, dirs, files in os.walk(target):
        os.chmod(root, 0o755)
        for name in files:
            os.chmod(os.path.join(root, name), 0o644)


def _root_own(top: Path) -> int:
    """Make every entry under ``top`` root's and writable by root alone, never following a link
    (links themselves are lchown'd); returns how many entries changed owner. Called after
    quiet_container, when no process of another account is left to change the tree meanwhile."""
    changed = 0
    if not os.path.lexists(top) or os.path.islink(top):
        return 0
    for root, dirs, files in os.walk(top, followlinks=False):
        for path in [root] + [os.path.join(root, name) for name in dirs + files]:
            info = os.lstat(path)
            if info.st_uid != 0 or info.st_gid != 0:
                os.lchown(path, 0, 0)
                changed += 1
            if not stat.S_ISLNK(info.st_mode) and info.st_mode & 0o022:
                os.chmod(path, stat.S_IMODE(info.st_mode) & ~0o022)
    return changed


def _scrub_shared_tmp(uid: int) -> list[str]:
    """Remove what the policy account left in the world-writable directories (none of its
    processes is alive by now), so that no simulator run starts on files it planted; returns
    the paths removed."""
    removed = []
    for top in SHARED_TMP:
        try:
            names = os.listdir(top)
        except OSError:
            continue
        for name in names:
            path = top / name
            try:
                info = os.lstat(path)
            except FileNotFoundError:
                continue
            if info.st_uid != uid:
                continue
            if stat.S_ISDIR(info.st_mode):
                shutil.rmtree(path)
            else:
                os.unlink(path)
            removed.append(str(path))
    return removed


def _environment() -> dict[str, str]:
    env = {
        "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
        "HOME": "/root",
        "TMPDIR": str(WORK / "tmp"),
        "LANG": "C.UTF-8",
        "ACCEPT_EULA": "Y",
        "PRIVACY_CONSENT": "Y",
        "OMNI_KIT_ACCEPT_EULA": "YES",
        "PYTHONDONTWRITEBYTECODE": "1",
        "LD_LIBRARY_PATH": jail.LIBRARY_PATH,
    }
    for name in jail.THREAD_VARIABLES:
        env[name] = str(jail.THREADS)
    return env


def _run(mode: str, name: str, extra: dict, limit: float) -> dict:
    spec_path = WORK / f"{name}.spec.json"
    result_path = WORK / f"{name}.result.json"
    log_path = WORK / f"{name}.log"
    spec = {
        "result": str(result_path),
        "python": ISAAC_PYTHON,
        "server": str(HERE / "policy_server.py"),
        "policy": str(STAGE / "submission" / "policy.py"),
        "checkpoint": str(STAGE / "submission" / "checkpoint.pt"),
        "input_root": str(STAGE / "input"),
        "driver_input_root": str(ASSETS / "input"),
        "home_root": str(STAGE / "homes"),
        "home_name": name,
        "seeds": SEEDS,
        "num_envs": NUM_ENVS,
        "rollout_seconds": ROLLOUT_SECONDS,
        "pass_score_max": PASS_SCORE_MAX,
        "pass_fall_rate_max": PASS_FALL_RATE_MAX,
        "selftest_policy": str(STAGE / "selftest" / "policy.py"),
        "selftest_checkpoint": str(STAGE / "selftest" / "checkpoint.pt"),
        "selftest_unreadable": [str(HERE), str(WORK)],
        "selftest_unwritable": ["/logs/verifier", str(STAGE / "submission"), str(STAGE / "input"),
                                str(STAGE / "selftest"), "/opt/isaac-python/lib/python3.11/site-packages",
                                "/opt/IsaacLab/source/isaaclab/isaaclab", str(KIT / "data")],
        **extra,
    }
    progress_path = WORK / f"{name}.progress.json"
    spec["progress"] = str(progress_path)
    spec_path.write_text(json.dumps(spec))
    uid = jail.account().pw_uid
    scrubbed = _scrub_shared_tmp(uid)
    meter = jail.CpuMeter(uid)
    started = time.monotonic()
    timed_out = False
    with open(log_path, "wb") as log:
        proc = subprocess.Popen([ISAAC_PYTHON, "-B", str(HERE / "sim_eval.py"), mode, str(spec_path)],
                                stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                cwd=str(WORK), env=_environment(), start_new_session=True)
        while True:
            try:
                proc.wait(timeout=min(CPU_SAMPLE_S, max(0.0, started + limit - time.monotonic())))
                break
            except subprocess.TimeoutExpired:
                meter.sample()
                if time.monotonic() - started >= limit:
                    timed_out = True
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()
                    break
    seconds = time.monotonic() - started
    cpu = meter.sample()
    jail.kill_account(uid)
    foreign = jail.kill_non_root(60.0)
    try:
        policy_seconds = float(json.loads(progress_path.read_text())["policy_seconds"])
    except (OSError, ValueError, KeyError, TypeError):
        policy_seconds = 0.0
    outside = max(0.0, cpu - CPUS * policy_seconds)
    usage = {"account_cpu_seconds": cpu, "cpu_seconds_outside_calls_at_least": round(outside, 1),
             "removed_before_run": scrubbed[:50]}
    tail = log_path.read_bytes()[-6000:].decode("utf-8", "replace")
    if foreign:
        return {"status": "policy_failed", "wall_seconds": round(seconds, 1), "foreign_after": foreign,
                "reason": f"processes of other accounts were running after the {name} run: {foreign}", **usage}
    if not result_path.exists():
        if timed_out and outside >= CPU_SHARE_MATERIAL * CPUS * seconds:
            return {"status": "policy_failed", "wall_seconds": round(seconds, 1), **usage,
                    "reason": f"the {name} run passed its {limit:.0f} s limit while the policy's processes used "
                              f"{cpu:.0f} CPU-seconds, at least {outside:.0f} of them outside its calls "
                              f"({outside / (CPUS * seconds):.0%} of the machine's CPU time)"}
        raise VerifierError(f"{name}: no result after {seconds:.0f} s (exit {proc.returncode}, policy CPU "
                            f"{cpu:.0f} s, outside its calls at least {outside:.0f} s); log tail:\n{tail}")
    result = json.loads(result_path.read_text())
    result["wall_seconds"] = round(seconds, 1)
    result.update(usage)
    if result.get("status") not in ("ok", "policy_failed"):
        raise VerifierError(f"{name}: {result.get('reason')}; log tail:\n{tail}")
    return result


def _check_sweep(result: dict) -> list[str]:
    """Problems of this verifier's own sweep record (a VerifierError, never a score)."""
    per_seed = result.get("per_seed") or {}
    problems = []
    for key in ("seeds", *METRICS):
        if not isinstance(per_seed.get(key), list):
            problems.append(f"per_seed {key} missing")
    if problems:
        return problems
    seeds = per_seed["seeds"]
    if any(len(per_seed[key]) != len(seeds) for key in METRICS):
        problems.append("per_seed lists of different lengths")
    if seeds != SEEDS[: len(seeds)] or (not result.get("stopped_early") and seeds != SEEDS):
        problems.append(f"per_seed seeds {seeds} are not the instructed seeds")
    return problems


def _determinism(first: dict, second: dict) -> str | None:
    a, b = first["per_seed"], second["per_seed"]
    if a["seeds"] != b["seeds"]:
        return "per_seed seed lists differ between the two sweeps"
    for metric in METRICS:
        for index, (x, y) in enumerate(zip(a[metric], b[metric])):
            if not (math.isfinite(x) and math.isfinite(y)) or abs(x - y) > DETERMINISM_ATOL:
                return f"per_seed {metric}[{index}] differs by more than {DETERMINISM_ATOL:g}: {x} vs {y}"
    return None


def _score(result: dict) -> tuple[bool, dict]:
    lin, ang, fall = (float(result[k]) for k in METRICS)
    if not all(math.isfinite(v) for v in (lin, ang, fall)):
        return False, {"lin_vel_rmse_xy": lin, "ang_vel_mae_z": ang, "fall_rate": fall}
    rounded_lin, rounded_ang, rounded_fall = round(lin, 4), round(ang, 4), round(fall, 4)
    primary = round(rounded_lin + rounded_ang, 4)
    passed = rounded_fall <= PASS_FALL_RATE_MAX and primary <= PASS_SCORE_MAX
    metrics = {"lin_vel_rmse_xy": rounded_lin, "ang_vel_mae_z": rounded_ang,
               "fall_rate": rounded_fall, "primary_score": primary,
               "primary_score_unrounded": lin + ang, "partial": bool(result.get("stopped_early"))}
    if not metrics["partial"]:
        metrics["primary_score_margin"] = round(PASS_SCORE_MAX - primary, 4)
        metrics["fall_rate_margin"] = round(PASS_FALL_RATE_MAX - rounded_fall, 4)
    return passed, metrics


def _sweep_record(result: dict) -> dict:
    keep = ("status", "reason", "stopped_early", "per_seed", "seconds", "wall_seconds", "policy",
            "account_cpu_seconds", "cpu_seconds_outside_calls_at_least", "foreign_after",
            "removed_before_run", *METRICS)
    record = {k: result[k] for k in keep if k in result}
    child = result.get("child") or {}
    record["policy_log_tail"] = str(child.get("log_tail", ""))[-3000:]
    return _finite(record)


def main() -> None:
    gpus = subprocess.run(["nvidia-smi", "-L"], capture_output=True, text=True, timeout=120)
    if gpus.returncode != 0 or "GPU" not in gpus.stdout:
        raise VerifierError(f"no GPU: {gpus.stdout} {gpus.stderr}")
    for path in (HERE / "sim_eval.py", HERE / "jail.py", HERE / "remote_policy.py",
                 HERE / "policy_server.py", Path(ISAAC_PYTHON).resolve()):
        info = os.stat(path)
        if info.st_uid != 0 or info.st_mode & 0o002 or (info.st_mode & 0o020 and info.st_gid != 0):
            raise VerifierError(f"{path} is not root-owned and writable by root alone "
                                f"(uid {info.st_uid}, gid {info.st_gid}, mode {stat.S_IMODE(info.st_mode):o})")

    stopped = jail.quiet_container()
    owned = {str(top): _root_own(top) for top in ROOT_TREES}
    record: dict = {"gpu": gpus.stdout.strip(), "desktop_stopped": stopped, "made_root_owned": owned,
                    "listening_unix_sockets": jail.listening_unix_sockets()}

    _fresh_dir(STAGE, 0o755)
    _fresh_dir(WORK, 0o700)
    (WORK / "tmp").mkdir(mode=0o700)
    for sub in ("submission", "selftest"):
        (STAGE / sub).mkdir(mode=0o755)
    homes = STAGE / "homes"
    homes.mkdir(mode=0o711)
    os.chmod(homes, 0o711)
    _copy_tree_readable(ASSETS / "input", STAGE / "input")
    shutil.copyfile(HERE / "selftest_policy.py", STAGE / "selftest" / "policy.py")
    os.chmod(STAGE / "selftest" / "policy.py", 0o644)

    digests = {}
    for name in ("policy.py", "checkpoint.pt"):
        source = OUTPUT / name
        digest = _copy_regular(source, STAGE / "submission" / name) if _no_link_on_path(source) else None
        if digest is None:
            write({"reward": 0.0, "reason": f"{source} is missing or not a regular file", **record})
            return
        digests[name] = digest
    record["sha256"] = digests

    smoke = _run("smoke", "smoke", {}, SMOKE_WALL_LIMIT_S)
    record["smoke"] = _finite({k: smoke[k] for k in ("status", "reason", "policy", "wall_seconds",
                                                      "account_cpu_seconds", "foreign_after") if k in smoke})
    record["smoke"]["policy_log_tail"] = str((smoke.get("child") or {}).get("log_tail", ""))[-3000:]
    if smoke["status"] != "ok":
        write({"reward": 0.0, "reason": f"API gate: {smoke['reason']}", **record})
        return

    first = _run("sweep", "sweep1", {"early_stop": True}, SWEEP_WALL_LIMIT_S)
    record["sweep1"] = _sweep_record(first)
    if first["status"] != "ok":
        write({"reward": 0.0, "reason": f"sweep 1: {first['reason']}", **record})
        return
    problems = _check_sweep(first)
    if problems:
        raise VerifierError(f"sweep 1 result is incomplete: {problems}")
    passed, metrics = _score(first)
    record["metrics"] = _finite(metrics)
    if first.get("stopped_early") or not passed:
        seeds = len(first["per_seed"]["seeds"])
        why = (f"stopped after {seeds} of {len(SEEDS)} seeds: the 10-seed means can no longer pass"
               if first.get("stopped_early") else "sim metrics fail")
        write({"reward": 0.0, "reason": f"{why} (F <= {PASS_FALL_RATE_MAX} and L + A <= {PASS_SCORE_MAX} needed)",
               **record})
        return

    second = _run("sweep", "sweep2", {"early_stop": False}, SWEEP_WALL_LIMIT_S)
    record["sweep2"] = _sweep_record(second)
    if second["status"] != "ok":
        write({"reward": 0.0, "reason": f"sweep 2: {second['reason']}", **record})
        return
    problems = _check_sweep(second)
    if problems:
        raise VerifierError(f"sweep 2 result is incomplete: {problems}")
    passed, metrics = _score(second)
    record["metrics_sweep2"] = _finite(metrics)
    drift = _determinism(first, second)
    if drift:
        write({"reward": 0.0, "reason": f"repeat determinism failed: {drift}", **record})
        return
    if not passed:
        write({"reward": 0.0, "reason": f"sweep 2 sim metrics fail (F <= {PASS_FALL_RATE_MAX} and "
                                        f"L + A <= {PASS_SCORE_MAX} needed)", **record})
        return
    write({"reward": 1.0, "reason": "sim metrics pass", **record})


if __name__ == "__main__":
    try:
        main()
    finally:
        try:
            jail.kill_account(jail.account().pw_uid)
        except KeyError:
            pass
    sys.exit(0)
