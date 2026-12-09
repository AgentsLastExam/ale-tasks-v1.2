"""Score output/pipeline_dit.py by running it on real Diffusers 0.35.1 schedulers and tiny random
models, and comparing what it hands the scheduler and the VAE with two trusted references.

The five items of v1.1's scorer, 0.2 each, each now measured:
1. default_flag_false: called without cfg_on_3_channels and called with False (DDIM, guidance on),
   the pipeline matches the references both times (they leave the flag at its default, False), and
   the two runs agree with each other.
2. cfg_3_channels: cfg_on_3_channels=True guides only the first three channels, under input/sample.py's
   DDPM learned_range scheduler and under EulerDiscreteScheduler.
3. cfg_all_channels_and_guidance_off: False guides all four latent channels, and guidance_scale 1.0
   guides nothing, under DDIM and under Euler. Guidance below 1 is never used: input/sample.py
   rejects it and the instruction does not say what it means.
4. no_scale_model_input: a DDPM learned_range scheduler that has no scale_model_input.
5. variance_routing: a fixed-variance DDPM gets only the four denoising channels of the 8-channel
   prediction; a learned_range DDPM (flag False) and a learned DDPM (flag True) get all eight, the
   variance channels unguided.

Every sub-run draws its own parameters at verification time (labels, seed, model seed, guidance,
steps), so outputs for fixed inputs cannot be hard-coded. An item passes when each of its sub-runs
matches: scheduler.step is called once per timestep, and at every call the timestep, the model
output (all channels) and the sample match, as does every latent handed to vae.decode, within
|candidate - expected| <= 1e-5 + 1e-5 * max|expected| per array. Pipelines may run the conditional
and unconditional halves as one doubled batch or not; with a doubled batch either half, used
consistently, is the one compared. Item 1's two runs are compared with each other only after each
has matched the references: the agent's file runs in the process that writes the records, so two
runs agreeing proves nothing by itself.

The references are v1.1's released one (tests/assets/reference_v11.py) and the same with the
initial noise scaled by scheduler.init_noise_sigma, as Diffusers' own pipelines do
(tests/assets/reference_full.py, what solution writes). They differ only under Euler,
whose init_noise_sigma is not 1, and a sub-run matching either passes: v1.1 never required
init_noise_sigma, and three of its full-score runs scale by it.

The tolerance: valid variants (one batch or two, the halves in either order, 1/s * x or x / s)
differ from the references by at most about 1e-7 relative, float32 rounding; wrong ones by order 1.

Isolation: the agent's file runs only in child processes under the account ditcand (setpriv with
no-new-privs, no groups or capabilities, a fresh environment of a few fixed variables with nothing
inherited, python -I -B, rlimits of 3 GiB of address space and 90 s of CPU, a 45 s timeout, and a
seccomp filter that refuses sockets: a runc verifier has open egress and cannot create a network
namespace). A child sees a root-owned copy
of the file, the harness and its sub-run's parameters; the references, the expected records,
this file and the tolerances are root-only. The expected records come from a separate trusted
process run before any agent code. Each child writes raw arrays to a file in its own directory,
which this process opens with O_NOFOLLOW and reads only if it is a regular file the child owns
with one link, under 64 MiB, parsed as .npy members without pickle; it never reads the child's
stdout or exit status. Every ditcand process is killed after each child (every thread group with a
live thread: a leader that exited is a zombie while its sibling threads run). Before any agent code
runs, a self-test child with parameters of its own checks what the jail denies and runs the
trusted reference inside it; a failure there is a verifier error, not a score.

The verifier's container boots the base image's desktop (supervisord: Xvnc :1 without -auth on a
world-writable socket, PulseAudio, a GNOME session with its D-Bus buses, the system bus, noVNC).
Through the X server a child could type a command into the desktop and so start a process of the
desktop user, outside the filter and the uid, with network access, that outlives the child; the
filter already refuses the socket that takes (calibration case xroute_desktop_probe, run with the
desktop up). Before the first child, the desktop is also stopped: supervisord (root, PID 1, the
container ends with it) is reloaded with its program directory moved aside, so it stops its
programs and starts none, and every process that is not root's is killed until none has appeared
for QUIET_S seconds. After each child, once every ditcand process is dead, every process that is
not root's is killed; one of another account can only have come from the child, and the reward is
then 0 (no further sub-run runs).

A missing, non-regular, empty or oversized output/pipeline_dit.py scores 0; an import failure, an
exception or a mismatch fails the sub-runs it touches. A verifier-side failure (a trusted
reference failing, the jail not holding) raises, so no reward is written.
"""

import io
import json
import os
import pwd
import resource
import secrets
import shutil
import signal
import stat
import subprocess
import tempfile
import time
import zipfile
from pathlib import Path

import numpy as np
from orbit_verify import write

OUTPUT = Path("/media/user/data/agenthle/computing_math/dit_pipeline_cfg_alignment_fid_256_001/base/output/pipeline_dit.py")
STAGE = Path.cwd()
PYTHON = "/opt/python/bin/python3"
HARNESS = STAGE / "dit_harness.py"
REFERENCES = {"full": STAGE / "assets" / "reference_full.py", "v11": STAGE / "assets" / "reference_v11.py"}
PUBLIC = Path("/opt/dit-verify")       # what the jailed children may read
PRIVATE = Path("/var/lib/dit-verify")  # root-only: expected records, trusted logs
ACCOUNT = pwd.getpwnam("ditcand")
UID, GID = ACCOUNT.pw_uid, ACCOUNT.pw_gid
ATOL = RTOL = 1e-5
MAX_SOURCE = 4 << 20
MAX_RESULT = 64 << 20
CHILD_TIMEOUT = 45  # an honest child takes about 4 s; 12 of them must fit [verifier].timeout_sec
SUPERVISOR_PROGRAMS = Path("/etc/supervisor/conf.d")  # the base image's desktop programs
QUIET_S = 3.0  # no process of another account for this long counts as stopped
WEIGHT = 0.2

ITEMS = {
    "default_flag_false": ["default_omitted", "default_false"],
    "cfg_3_channels": ["three_ddpm_learned_range", "three_euler"],
    "cfg_all_channels_and_guidance_off": ["all_ddim", "all_euler", "off_ddim", "off_euler"],
    "no_scale_model_input": ["three_ddpm_no_scale"],
    "variance_routing": ["three_ddpm_fixed_small", "all_ddpm_learned_range", "three_ddpm_learned"],
}
SUBRUNS = {  # name: (scheduler, cfg_on_3_channels (None: not passed), guidance: "on" or "one" (1.0))
    "default_omitted": ("ddim", None, "on"),
    "default_false": ("ddim", False, "on"),
    "three_ddpm_learned_range": ("ddpm_learned_range", True, "on"),
    "three_euler": ("euler", True, "on"),
    "all_ddim": ("ddim", False, "on"),
    "all_euler": ("euler", False, "on"),
    "off_ddim": ("ddim", True, "one"),
    "off_euler": ("euler", False, "one"),
    "three_ddpm_no_scale": ("ddpm_learned_range_no_scale", True, "on"),
    "three_ddpm_fixed_small": ("ddpm_fixed_small", True, "on"),
    "all_ddpm_learned_range": ("ddpm_learned_range", False, "on"),
    "three_ddpm_learned": ("ddpm_learned", True, "on"),
}


def draw_runs():
    rng = secrets.SystemRandom()

    def draw(name, scheduler, flag, guidance):
        batch = rng.choice([2, 3])
        value = {"on": round(rng.uniform(1.25, 4.0), 3), "one": 1.0}[guidance]
        return {"name": name, "scheduler": scheduler, "flag": flag, "guidance": value,
                "steps": rng.choice([3, 4, 5]), "labels": rng.sample(range(1000), batch),
                "seed": rng.randrange(2**31), "model_seed": rng.randrange(2**31)}

    runs = {name: draw(name, *spec) for name, spec in SUBRUNS.items()}
    runs["default_false"] = dict(runs["default_omitted"], name="default_false", flag=False)
    return runs, draw("selftest", "ddpm_learned_range", False, "on")


def live_groups():
    """(pid, uids, name) of every thread group with a live thread: the real, effective, saved and
    file uids of its live threads, every thread looked at, not only the group leader. gVisor cannot
    list the task directory of a group whose leader has exited while another thread runs on; there
    the group's own status, a zombie that still counts more than one thread, stands for it."""
    found = []
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            tids = os.listdir(f"/proc/{entry}/task")
        except OSError:
            try:
                lines = Path(f"/proc/{entry}/status").read_text().splitlines()
            except OSError:
                continue
            fields = dict(line.split(":", 1) for line in lines if ":" in line)
            zombie = fields.get("State", "").strip()[:1] in ("Z", "X")
            if zombie and int((fields.get("Threads") or "1").strip() or 1) < 2:
                continue
            uids = {int(u) for u in fields.get("Uid", "").split()[:4]}
            if uids:
                found.append((int(entry), uids, fields.get("Name", "").strip()))
            continue
        uids, name = set(), ""
        for tid in tids:
            try:
                lines = Path(f"/proc/{entry}/task/{tid}/status").read_text().splitlines()
            except OSError:
                continue
            fields = dict(line.split(":", 1) for line in lines if ":" in line)
            state = fields.get("State", "").split()
            if state and state[0] in ("Z", "X"):
                continue
            uids.update(int(u) for u in fields.get("Uid", "").split()[:4])
            name = name or fields.get("Name", "").strip()
        if uids:
            found.append((int(entry), uids, name))
    return found


def kill_account():
    """SIGKILL every thread group with a live thread whose real, effective, saved or file uid is
    ditcand; return how many were alive at the first look."""
    deadline, first = time.monotonic() + 30, None
    while True:
        alive = [pid for pid, uids, _ in live_groups() if UID in uids]
        first = len(alive) if first is None else first
        if not alive:
            return first
        for pid in alive:
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        if time.monotonic() > deadline:
            raise RuntimeError(f"could not kill ditcand processes {alive}")
        time.sleep(0.05)


def kill_non_root(timeout_s):
    """SIGKILL every process that is not root's until none has appeared for QUIET_S seconds;
    return (uids, name) of each one killed."""
    killed, quiet_since, deadline = {}, None, time.monotonic() + timeout_s
    while True:
        now = time.monotonic()
        alive = [(pid, uids, name) for pid, uids, name in live_groups() if uids - {0}]
        if alive:
            quiet_since = None
            for pid, uids, name in alive:
                try:
                    os.kill(pid, signal.SIGKILL)
                    killed[pid] = (uids, name)
                except ProcessLookupError:
                    pass
        elif quiet_since is None:
            quiet_since = now
        elif now - quiet_since >= QUIET_S:
            return list(killed.values())
        if now > deadline:
            raise RuntimeError(f"processes of other accounts keep running: {[f'{max(u)}:{n}' for _, u, n in alive]}")
        time.sleep(0.1)


def foreign_processes():
    """After a child, once every ditcand process is dead: kill every process that is not root's;
    return 'uid:name' of those of another account."""
    return sorted(f"{max(uids - {0, UID})}:{name}" for uids, name in kill_non_root(60) if uids - {0, UID})


def quiet_container():
    """Stop the desktop and every process that is not root's (see the module docstring); return
    'uid:name' of each process killed."""
    supervisors = [pid for pid, uids, name in live_groups() if uids == {0} and name.startswith("supervisord")]
    programs = os.path.lexists(SUPERVISOR_PROGRAMS) and stat.S_ISDIR(os.lstat(SUPERVISOR_PROGRAMS).st_mode)
    confs = sorted(SUPERVISOR_PROGRAMS.glob("*.conf")) if programs else []
    if supervisors and confs:
        aside = Path(tempfile.mkdtemp(prefix="supervisor-programs-", dir=SUPERVISOR_PROGRAMS.parent))
        for conf in confs:
            os.rename(conf, aside / conf.name)
        for pid in supervisors:
            os.kill(pid, signal.SIGHUP)
    return sorted(f"{max(uids)}:{name}" for uids, name in kill_non_root(120))


def limits():
    for limit, value in [(resource.RLIMIT_CORE, 0), (resource.RLIMIT_CPU, 90),
                         (resource.RLIMIT_FSIZE, 256 << 20), (resource.RLIMIT_NPROC, 512),
                         (resource.RLIMIT_NOFILE, 1024), (resource.RLIMIT_AS, 3 << 30)]:
        resource.setrlimit(limit, (value, value))


def jailed(mode, spec, workdir):
    """Run the harness as ditcand; return whether it timed out, how many of its processes outlived
    it, and the processes of other accounts found once they are dead (its stdout and exit status
    are not read)."""
    spec_path = PUBLIC / "specs" / f"{workdir.name}.json"
    spec_path.write_text(json.dumps(spec))
    spec_path.chmod(0o644)
    env = {"PATH": "/usr/bin:/bin", "HOME": str(workdir), "TMPDIR": str(workdir), "LANG": "C.UTF-8",
           "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1",
           "HF_HUB_OFFLINE": "1", "HF_HOME": str(workdir / "hf")}
    command = ["setpriv", f"--reuid={UID}", f"--regid={GID}", "--clear-groups", "--no-new-privs",
               "--inh-caps=-all", "--bounding-set=-all", "--",
               PYTHON, "-I", "-B", str(PUBLIC / "dit_harness.py"), mode, str(spec_path)]
    kill_account()
    process = subprocess.Popen(command, cwd=workdir, env=env, stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               preexec_fn=limits, start_new_session=True, close_fds=True)
    timed_out = False
    try:
        process.wait(timeout=CHILD_TIMEOUT)
    except subprocess.TimeoutExpired:
        timed_out = True
    leftover = max(0, kill_account() - timed_out)
    process.wait()
    return timed_out, leftover, foreign_processes()


def workdir_for(name):
    path = PUBLIC / "work" / name
    path.mkdir(mode=0o700)
    os.chown(path, UID, GID)
    return path


def read_npz(path, owner):
    """Arrays from an .npz written by someone untrusted, or (None, why it is unusable)."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except OSError as exc:
        return None, f"no result file ({exc.strerror})"
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            return None, "result is not a regular file"
        if info.st_uid != owner:
            return None, f"result owned by uid {info.st_uid}"
        if info.st_nlink != 1:
            return None, "result has other links"
        if info.st_size > MAX_RESULT:
            return None, "result larger than 64 MiB"
        data = os.read(fd, MAX_RESULT + 1)
    finally:
        os.close(fd)
    try:
        arrays, total = {}, 0
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            members = archive.infolist()
            if len(members) > 2000:
                return None, "result has too many members"
            for member in members:
                total += member.file_size
                if not member.filename.endswith(".npy") or total > 4 * MAX_RESULT:
                    return None, "result is not a small .npz of arrays"
                raw = archive.read(member)
                arrays[member.filename[:-4]] = np.lib.format.read_array(io.BytesIO(raw), allow_pickle=False)
        return arrays, None
    except Exception as exc:  # the child's bytes: anything unreadable fails the sub-run
        return None, f"unreadable result ({type(exc).__name__})"


def records(arrays):
    """(steps [(t, model_output, sample)], decodes [latent], error text) or (None, None, why)."""
    try:
        error = str(arrays["error"].item())[:2000]
        n_steps, n_decodes = int(arrays["n_steps"]), int(arrays["n_decodes"])
        if not (0 <= n_steps <= 100 and 0 <= n_decodes <= 100):
            return None, None, "implausible record counts"
        steps, decodes = [], []
        for i in range(n_steps):
            if not bool(arrays[f"step{i}_ok"]):
                steps.append(None)
                continue
            t = float(arrays[f"step{i}_t"])
            model_output = arrays[f"step{i}_model_output"].astype(np.float64)
            sample = arrays[f"step{i}_sample"].astype(np.float64)
            steps.append((t, model_output, sample))
        for i in range(n_decodes):
            decodes.append(arrays[f"decode{i}"].astype(np.float64) if bool(arrays[f"decode{i}_ok"]) else None)
        return (steps, decodes, error)
    except Exception as exc:  # malformed records from the child
        return None, None, f"malformed records ({type(exc).__name__})"


def close(candidate, expected, worst=None):
    """None when candidate matches expected within the tolerance, else the difference. worst, a
    one-item list, keeps the largest difference seen as a fraction of the tolerance."""
    if candidate.shape != expected.shape:
        return f"shape {tuple(candidate.shape)}, expected {tuple(expected.shape)}"
    if not np.isfinite(candidate).all():
        return "non-finite values"
    scale = float(np.max(np.abs(expected))) if expected.size else 0.0
    delta = float(np.max(np.abs(candidate - expected))) if expected.size else 0.0
    if worst is not None:
        worst[0] = max(worst[0], delta / (ATOL + RTOL * scale))
    if delta > ATOL + RTOL * scale:
        return f"differs by {delta:.3g} (scale {scale:.3g})"
    return None


def half(array, batch, which):
    if array.ndim < 1:
        return None
    if array.shape[0] == batch:
        return array
    if array.shape[0] == 2 * batch:
        return array[:batch] if which == 0 else array[batch:]
    return None


def compare_half(steps, decoded, exp_steps, expected_decoded, batch, which, worst):
    for i, ((t, model_output, sample), (et, emo, es)) in enumerate(zip(steps, exp_steps)):
        if not abs(t - et) <= 1e-6 * max(1.0, abs(et)):
            return f"step {i}: timestep {t}, expected {et}"
        for label, value, want in (("model_output", model_output, emo), ("sample", sample, es)):
            picked = half(value, batch, which)
            if picked is None:
                return f"step {i}: {label} of shape {tuple(value.shape)} for {batch} samples"
            problem = close(picked, want, worst)
            if problem:
                return f"step {i}: {label} {problem}"
    picked = half(decoded, batch, which)
    if picked is None:
        return f"vae.decode latents of shape {tuple(decoded.shape)} for {batch} samples"
    problem = close(picked, expected_decoded, worst)
    return f"decoded latents {problem}" if problem else None


def compare(candidate, expected, batch):
    """(None, largest difference as a fraction of the tolerance) when the candidate's records match
    the expected ones, else (the first difference, None)."""
    steps, decodes, error = candidate
    exp_steps, exp_decodes, _ = expected
    if error:
        return f"pipeline raised {error}", None
    if len(steps) != len(exp_steps):
        return f"scheduler.step called {len(steps)} times, expected {len(exp_steps)}", None
    if any(step is None for step in steps):
        return "scheduler.step called with unusable arguments", None
    if not decodes or any(latent is None for latent in decodes):
        return "vae.decode not called with a latent tensor", None
    try:
        decoded = np.concatenate(decodes, axis=0)
    except ValueError:
        return "vae.decode latents of different shapes", None
    expected_decoded = np.concatenate(exp_decodes, axis=0)
    for which in (0, 1):
        worst = [0.0]
        problem = compare_half(steps, decoded, exp_steps, expected_decoded, batch, which, worst)
        if problem is None:
            return None, worst[0]
        first = first if which else problem
    return first, None


def same_runs(a, b):
    """Item 1, once both runs match the references: the run without the argument against the run
    with False, record by record."""
    for label, run in (("without the argument", a), ("with False", b)):
        if run[2]:
            return f"pipeline raised {run[2]} {label}"
        if not run[0] or any(step is None for step in run[0]) or not run[1] or any(d is None for d in run[1]):
            return f"no complete scheduler.step and vae.decode records {label}"
    if len(a[0]) != len(b[0]) or len(a[1]) != len(b[1]):
        return "different numbers of scheduler.step or vae.decode calls"
    for i, (x, y) in enumerate(zip(a[0], b[0])):
        for label, p, q in (("model_output", x[1], y[1]), ("sample", x[2], y[2])):
            problem = close(p, q)
            if problem or x[0] != y[0]:
                return f"step {i}: {label} {problem or 'timestep'} between the two calls"
    for i, (x, y) in enumerate(zip(a[1], b[1])):
        problem = close(x, y)
        if problem:
            return f"decoded latents {problem} between the two calls"
    return None


def fresh(path, mode):
    if path.exists() or path.is_symlink():
        shutil.rmtree(path)
    path.mkdir(mode=mode, parents=True)
    path.chmod(mode)


def main():
    try:
        info = os.lstat(OUTPUT)
    except FileNotFoundError:
        write({"reward": 0.0, "error": f"missing output: {OUTPUT}"})
        return
    if not stat.S_ISREG(info.st_mode):
        write({"reward": 0.0, "error": "output/pipeline_dit.py is not a regular file"})
        return
    if info.st_size == 0 or info.st_size > MAX_SOURCE:
        write({"reward": 0.0, "error": f"output/pipeline_dit.py has {info.st_size} bytes"})
        return
    fd = os.open(OUTPUT, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        source = os.read(fd, MAX_SOURCE + 1)
    finally:
        os.close(fd)
    for path in [HARNESS, *REFERENCES.values()]:
        if not path.is_file():
            raise RuntimeError(f"verifier file missing: {path}")

    os.chmod(STAGE, 0o700)
    stopped = quiet_container()
    kill_account()
    fresh(PRIVATE, 0o700)
    fresh(PUBLIC, 0o755)
    for sub, mode in (("specs", 0o755), ("work", 0o711), ("candidate", 0o755), ("selftest", 0o755)):
        (PUBLIC / sub).mkdir(mode=mode)
        (PUBLIC / sub).chmod(mode)
    shutil.copyfile(HARNESS, PUBLIC / "dit_harness.py")
    (PUBLIC / "dit_harness.py").chmod(0o644)

    # Expected records, from the trusted references in a process of their own, before any agent code.
    runs, probe_run = draw_runs()
    trusted_spec = PRIVATE / "trusted.json"
    trusted_spec.write_text(json.dumps({"references": {k: str(v) for k, v in REFERENCES.items()},
                                        "out_dir": str(PRIVATE / "expected"),
                                        "runs": [*runs.values(), probe_run]}))
    env = {"PATH": "/usr/bin:/bin", "HOME": str(PRIVATE), "LANG": "C.UTF-8", "OMP_NUM_THREADS": "1",
           "MKL_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "HF_HUB_OFFLINE": "1"}
    trusted = subprocess.run([PYTHON, "-I", "-B", str(HARNESS), "trusted", str(trusted_spec)], cwd=PRIVATE,
                             env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=900)
    if trusted.returncode != 0:
        raise RuntimeError(f"trusted references failed: {trusted.stderr[-3000:]}")
    expected = {}
    for name in [*runs, "selftest"]:
        for variant in REFERENCES:
            arrays, problem = read_npz(PRIVATE / "expected" / f"{name}__{variant}.npz", 0)
            record = records(arrays) if arrays is not None else (None, None, problem)
            if record[0] is None or record[2]:
                raise RuntimeError(f"trusted record {name}/{variant} unusable: {record[2]}")
            batch = len((runs.get(name) or probe_run)["labels"])  # references run [conditional; unconditional]
            steps = [(t, half(mo, batch, 0), half(s, batch, 0)) for t, mo, s in record[0]]
            decodes = [half(np.concatenate(record[1], axis=0), batch, 0)]
            if any(a is None for step in steps for a in step[1:]) or decodes[0] is None:
                raise RuntimeError(f"trusted record {name}/{variant} has an unexpected batch size")
            expected[name, variant] = (steps, decodes, "")

    # Self-test, with parameters of its own: the jail must deny what it promises, and the trusted
    # reference must run inside it. Its record and the reference copy are gone before agent code runs.
    shutil.copyfile(REFERENCES["full"], PUBLIC / "selftest" / "pipeline_dit.py")
    (PUBLIC / "selftest" / "pipeline_dit.py").chmod(0o644)
    work = workdir_for("selftest")
    _, _, foreign = jailed("selftest", {"pipeline": str(PUBLIC / "selftest" / "pipeline_dit.py"), "result": str(work / "result.npz"),
                        "run": probe_run, "must_not_read": [str(STAGE), str(PRIVATE), "/root"],
                        "must_not_write": ["/logs/verifier/.jail-probe", str(PUBLIC / "dit_harness.py"),
                                           str(PRIVATE / "probe")]}, work)
    if foreign:
        raise RuntimeError(f"jail self-test: processes of other accounts appeared: {foreign}")
    shutil.rmtree(PUBLIC / "selftest")
    arrays, problem = read_npz(work / "result.npz", UID)
    shutil.rmtree(work)
    if arrays is None:
        raise RuntimeError(f"jail self-test wrote no result: {problem}")
    probes = json.loads(str(arrays.pop("probes").item()))
    if not all(probes.values()):
        raise RuntimeError(f"jail self-test: not denied: {[k for k, v in probes.items() if not v]}")
    mismatch, _ = compare(records(arrays), expected["selftest", "full"], len(probe_run["labels"]))
    if mismatch:
        raise RuntimeError(f"jail self-test: the trusted reference does not run in the jail: {mismatch}")

    # The agent's file, one jailed child per sub-run.
    (PUBLIC / "candidate" / "pipeline_dit.py").write_bytes(source)
    (PUBLIC / "candidate" / "pipeline_dit.py").chmod(0o644)
    outcomes, leftovers = {}, {}
    for name, run in runs.items():
        work = workdir_for(name)
        timed_out, leftover, foreign = jailed("candidate", {"pipeline": str(PUBLIC / "candidate" / "pipeline_dit.py"),
                                                            "result": str(work / "result.npz"), "run": run}, work)
        if foreign:
            write({"reward": 0.0, "error": f"processes of other accounts appeared during sub-run {name}: {foreign}",
                   "desktop_stopped": stopped})
            return
        if leftover:
            leftovers[name] = leftover
        arrays, problem = read_npz(work / "result.npz", UID)
        if arrays is None and timed_out:
            problem = f"killed after the {CHILD_TIMEOUT} s timeout, no result"
        outcomes[name] = records(arrays) if arrays is not None else (None, None, problem)
    kill_account()

    def check(name):
        """(whether the sub-run matches either trusted reference, the detail for the report)."""
        outcome = outcomes[name]
        if outcome[0] is None:
            return False, outcome[2]
        tried = {v: compare(outcome, expected[name, v], len(runs[name]["labels"])) for v in REFERENCES}
        matched = {v: worst for v, (p, worst) in tried.items() if p is None}
        if matched:
            return True, (f"matches reference {' and '.join(matched)} (largest difference "
                          f"{max(matched.values()):.2g} of the tolerance)")
        reasons = {v: p for v, (p, _) in tried.items()}
        return False, (reasons["full"] if len(set(reasons.values())) == 1 else
                       "; ".join(f"against {v}: {p}" for v, p in reasons.items()))

    report, passed = {}, 0
    for item, names in ITEMS.items():
        checked = {name: check(name) for name in names}
        ok = all(good for good, _ in checked.values())
        detail = {name: text for name, (_, text) in checked.items()}
        if item == "default_flag_false" and ok:
            problem = same_runs(outcomes["default_omitted"], outcomes["default_false"])
            detail["default_omitted == default_false"] = problem or "match"
            ok = problem is None
        passed += ok
        report[item] = {"passed": ok, "runs": detail}
    reward = min(1.0, max(0.0, round(WEIGHT * passed, 2)))
    write({"reward": reward, "items_passed": passed, "items": report,
           "processes_killed_after_run": leftovers, "desktop_stopped": stopped,
           "parameters": {name: {k: v for k, v in run.items() if k != "name"} for name, run in runs.items()}})


main()
