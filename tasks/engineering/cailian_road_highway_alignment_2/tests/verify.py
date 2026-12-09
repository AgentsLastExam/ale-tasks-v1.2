"""Reopen the agent's FreeCAD Road document and score it as v1.1's evaluate() did.

entry.FCMacro, native_adapter.py, road_compat.py and terrain_sampling.py are v1.1's
scripts/ files and v11_score.py its scoring code. As in v1.1's _evaluate_native_road(),
FreeCAD runs the adapter under xvfb-run on one CPU for at most 300 s, with a clean
environment and one BLAS/OpenMP thread; it writes a receipt, and a receipt with an error
(a missing or invalid submission) scores 0 through the v1.1 rubric. A failed run or an
unusable receipt is an environment failure, which v1.1 raised rather than scored, so it
fails verification here too.

This is a separate verifier: it holds only the two submitted files, at their task paths, and
reads the terrain from its own copy. v1.1 ran the adapter from the agent's writable
software/ directory, in the agent's machine and home.
"""

import json
import math
import os
import pwd
import shutil
import signal
import stat
import subprocess
import sys
import time
from pathlib import Path

from orbit_verify import write

sys.path.insert(0, str(Path(__file__).resolve().parent))
from v11_score import _score_native_road  # noqa: E402

TASK = Path("/media/user/data/agenthle/engineering/cailian_road_highway_alignment_2/base")
WORK = Path("/var/tmp/cailian-evaluation")
ADAPTER = WORK / "adapter"
EXTRACT = WORK / "tmp"
TERRAIN = WORK / "declared-survey-terrain.obj"
RUNTIME = "/opt/cailian-road"
SCRIPTS = ("entry.FCMacro", "native_adapter.py", "road_compat.py", "terrain_sampling.py")
CLEAN_PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
ACCOUNT = "user"


class NativeRoadEnvironmentError(RuntimeError):
    pass


def account_uid() -> int:
    return pwd.getpwnam(ACCOUNT).pw_uid


def kill_account_processes(deadline_s: float = 30.0) -> list:
    """SIGKILL every process of the adapter account and wait until none remain, returning any that
    outlast the deadline. FreeCAD forks workers and xvfb-run starts an X server; a process-group
    kill reaps the ones that stay in the session, and this sweep by real uid also reaps any that
    put themselves in a new session, so no account process is still alive to race root's read of
    the receipt it wrote. The account runs only this adapter in the separate verifier."""
    uid = account_uid()

    def has_live_thread(pid: int) -> bool:
        """True while the process has a task that is not a zombie. A zombie (state Z, or X while
        it is reaped) runs no code and holds no resources, so it is not a survivor even though its
        /proc entry still reports the account's uid; a process whose leader thread exited while a
        sibling runs still has a live task here (the thread-survivor escape). gVisor cannot list
        the task directory of such a process; there its own status, a zombie that still counts
        more than one thread, stands for it."""
        try:
            tids = os.listdir(f"/proc/{pid}/task")
        except OSError:
            try:
                with open(f"/proc/{pid}/status") as handle:
                    fields = dict(line.split(":", 1) for line in handle if ":" in line)
            except OSError:
                return False
            state = fields.get("State", "").split()
            threads = int((fields.get("Threads") or "1").strip() or 1)
            return not (state and state[0] in ("Z", "X") and threads < 2)
        for tid in tids:
            try:
                with open(f"/proc/{pid}/task/{tid}/stat") as handle:
                    fields = handle.read()
                state = fields[fields.rfind(")") + 2]
            except (OSError, IndexError):
                continue
            if state not in ("Z", "X"):
                return True
        return False

    def alive() -> list:
        found = []
        for entry in os.listdir("/proc"):
            if not entry.isdigit():
                continue
            try:
                owned = os.stat(f"/proc/{entry}").st_uid == uid
            except OSError:
                continue
            if owned and has_live_thread(int(entry)):
                found.append(int(entry))
        return found

    deadline = time.monotonic() + deadline_s
    while True:
        pids = alive()
        if not pids:
            return []
        for pid in pids:
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass
        if time.monotonic() > deadline:
            return alive()
        time.sleep(0.1)


def read_account_file(path: Path) -> bytes:
    """Read a file the account wrote at a fixed path, refusing to follow a link into anything it
    did not write: no path component a symlink, the target a regular file the account owns with a
    single link, opened O_NOFOLLOW with an inode re-check."""
    uid = account_uid()
    probe = Path(path.anchor)
    info = None
    for part in path.relative_to(path.anchor).parts:
        probe = probe / part
        info = os.lstat(probe)
        if stat.S_ISLNK(info.st_mode):
            raise NativeRoadEnvironmentError(f"Receipt path component is a link: {probe}")
    if info is None or not stat.S_ISREG(info.st_mode) or info.st_uid != uid or info.st_nlink != 1:
        raise NativeRoadEnvironmentError(f"Receipt is not a regular file of {ACCOUNT}: {path}")
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        if os.fstat(descriptor).st_ino != info.st_ino:
            raise NativeRoadEnvironmentError(f"Receipt changed while it was read: {path}")
        chunks = []
        while True:
            chunk = os.read(descriptor, 1 << 20)
            if not chunk:
                break
            chunks.append(chunk)
    finally:
        os.close(descriptor)
    return b"".join(chunks)


def prepare() -> None:
    if WORK.is_symlink() or WORK.is_file():
        WORK.unlink()
    elif WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir()
    shutil.chown(WORK, "user", "user")
    ADAPTER.mkdir()
    for name in SCRIPTS:
        shutil.copyfile(name, ADAPTER / name)
    # FreeCAD runs unprivileged and cannot enter the framework's staging directory. The adapter
    # reads the mesh and opens the native document beside it.
    for suffix in (".obj", ".FCStd"):
        shutil.copyfile(f"assets/declared-survey-terrain{suffix}", TERRAIN.with_suffix(suffix))
    EXTRACT.mkdir()
    shutil.chown(EXTRACT, "user", "user")


def run_adapter(request_path: Path) -> None:
    allowed = os.sched_getaffinity(0)
    cpu = 3 if 3 in allowed else max(allowed)
    command = [
        "runuser", "-u", "user", "--",
        "env", "-i", f"PATH={CLEAN_PATH}", "HOME=/home/user", "USER=user", "LOGNAME=user",
        "SHELL=/bin/bash", "APPIMAGE_EXTRACT_AND_RUN=1", f"TMPDIR={EXTRACT}",
        "OMP_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1",
        "QTWEBENGINE_DISABLE_SANDBOX=1", f"CAILIAN_NATIVE_REQUEST={request_path}",
        "timeout", "300", "taskset", "-c", str(cpu),
        "xvfb-run", "-a", "-e", str(WORK / "xvfb.log"),
        f"{RUNTIME}/FreeCAD.AppImage",
        "--user-cfg", str(WORK / "FreeCAD-user.cfg"),
        "--system-cfg", str(WORK / "FreeCAD-system.cfg"),
        str(ADAPTER / "entry.FCMacro"),
    ]  # fmt: skip
    # A new session puts the whole adapter tree in one process group, so killpg reaps every
    # descendant, not only the direct child; the sweep by account uid afterwards also reaps any
    # that escaped into their own session, and no account process is left alive before root reads
    # the receipt.
    process = subprocess.Popen(
        command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, errors="replace", start_new_session=True,
    )
    timed_out = False
    try:
        _stdout, stderr = process.communicate(timeout=320)
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except OSError:
            pass
        _stdout, stderr = process.communicate()
    finally:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except OSError:
            pass
        survivors = kill_account_processes()
        shutil.rmtree(EXTRACT, ignore_errors=True)
    if survivors:
        raise NativeRoadEnvironmentError(
            f"Native Road adapter left live {ACCOUNT} processes after the kill: {survivors}"
        )
    if timed_out:
        raise NativeRoadEnvironmentError("Native Road command timed out")
    if process.returncode != 0:
        raise NativeRoadEnvironmentError(
            f"Native Road command failed: exit {process.returncode}\n{stderr[-4000:]}"
        )


def verify() -> dict:
    prepare()
    request_path = WORK / "evaluation-request.json"
    receipt_path = WORK / "native-verification.json"
    request = {
        "mode": "verify",
        "adapter_dir": str(ADAPTER),
        "runtime": RUNTIME,
        "terrain": str(TERRAIN),
        "alignment": str(TASK / "output/alignment.FCStd"),
        "tsv": str(TASK / "output/alignment_metrics.tsv"),
        "receipt": str(receipt_path),
    }
    request_path.write_text(json.dumps(request))
    run_adapter(request_path)
    try:
        verification = json.loads(read_account_file(receipt_path))
    except (OSError, json.JSONDecodeError) as error:
        raise NativeRoadEnvironmentError("Native Road verifier did not write valid JSON") from error
    verified = isinstance(verification, dict) and (
        verification.get("native_road_verified") is True
        or isinstance(verification.get("error"), str)
    )
    if not verified:
        raise NativeRoadEnvironmentError("Native Road verifier receipt is incomplete")
    score = _score_native_road(verification)
    return {"reward": score["final_score"] / 100.0, "score": score, "receipt": json_safe(verification)}


def json_safe(value):
    """The receipt in the JSON a result allows: a spiral's end radius is infinite in Road."""
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, dict):
        return {key: json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [json_safe(item) for item in value]
    return value


write(verify())
