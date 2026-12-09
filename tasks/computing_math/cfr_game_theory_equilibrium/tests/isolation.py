"""Run the submitted Tier 3 solver as an unprivileged account, offline, under a time limit, and read
what it wrote without trusting it. Adapted from education_info/marc_remediation_folio_overlay.

The verifier (verify.py, root) never imports or runs agent code in its own process. It starts a
launcher (``python -I -S -c <this module's source>``, root code read from the stage directory
before any account process ran, never an import from a directory), which before it executes the
program:

- raises its OOM score to 1000 and sets rlimits (no core dumps, 256 MiB per file, 4 GiB of
  address space, the run's CPU seconds, 1024 open files), so a runaway solver is what the kernel
  kills;
- drops every group and becomes the account ``cfrreplay`` (created by the verification image,
  tests/Dockerfile), which owns only the run's own directories: it cannot read the stage directory
  (0700, root) or write the interpreter, its site-packages or the verifier's result directory, all
  root's;
- sets no_new_privs and installs a seccomp filter, inherited by its threads, that refuses socket()
  for every address family (the verifier's Sandbox itself has open egress, and a runc container
  cannot make a network namespace), io_uring (which can make sockets) and the x32 ABI, allows
  socketpair() only for AF_UNIX, and refuses every new process: fork(), vfork() and clone()
  without CLONE_THREAD fail with EPERM, clone3() with ENOSYS, so glibc falls back to clone() and
  threads (NumPy's OpenBLAS pool included) still start; a call from another architecture kills
  the process. A solver is one process. Under gVisor every process of the Sandbox is also a host
  process in its cgroup: a fork bomb reached 5,084 processes and filled a 4 GiB verifier between
  two counts of MAX_PROCESSES, and the Sandbox hung until it was killed from the host. RLIMIT_NPROC
  would bound it, but under runc the kernel counts it per uid across every container on the Host,
  so another Sandbox's processes under the same uid would make execve fail with EAGAIN.

The program gets a fixed environment (nothing inherited), stdin from /dev/null, its own session,
and its stdout and stderr in a pipe whose tail is kept for the report (never forwarded). As soon
as it exits, its time limit passes or the account has more than MAX_PROCESSES thread groups at
once (a backstop: the filter allows one), every thread group of the account is killed, every live
thread counted (a group whose leader exited is still killed), and its files at the top of /tmp,
/var/tmp, /dev/shm and /run/lock are removed; only then does the parent read anything.

The verifier's container boots the base image's desktop (supervisord: Xvnc :1 without -auth on a
world-writable socket, PulseAudio, a GNOME session with its D-Bus buses, the system bus, noVNC).
Through the X server a process could type a command into the desktop and so start a process of
the desktop user, outside the filter and the uid, with network access and beyond the cleanup; the
filter already refuses the socket that takes (marc_remediation_folio_overlay's calibration case
xroute_desktop_probe, run with the desktop up: every socket() refused, xdotool cannot open the
display). Before the first account process, quiet_container() also stops all of it: supervisord
(root, PID 1, the container ends with it) is reloaded with its program directory moved aside, so
it stops its programs and starts none, and every process that is not root's is killed until none
has appeared for QUIET_S seconds. After each run, once the account's processes are dead, every
process that is not root's is killed and one of another account is reported
(RunResult.foreign_after): nothing is left to start one but the run.
"""

from __future__ import annotations

import os
import pwd
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path

ACCOUNT = "cfrreplay"
PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
THREADS = 4  # the Task's CPUs; task.toml sets the same thread variables for the agent
THREAD_VARIABLES = ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS")
SHARED_TMP = ("/tmp", "/var/tmp", "/dev/shm", "/run/lock")
SUPERVISOR_PROGRAMS = Path("/etc/supervisor/conf.d")  # the base image's desktop programs
QUIET_S = 3.0  # no process of another account for this long counts as stopped
# More thread groups of the account at once stop the run: a backstop, since the seccomp filter
# refuses every process but the one the launcher becomes.
MAX_PROCESSES = 128
try:  # read once, when the verifier imports this module (the launcher runs it from -c)
    _SOURCE = Path(__file__).read_text(encoding="utf-8")
except NameError:
    _SOURCE = None

_AF_UNIX = 1
_CLONE_THREAD = 0x00010000
_EPERM, _ENOSYS = 1, 38
# Per architecture: the audit arch, socket(), socketpair(), clone(), the syscalls refused with
# EPERM (io_uring's three; fork and vfork where they exist) and clone3(), refused with ENOSYS.
_FILTERS = {
    "x86_64": (0xC000003E, 41, 53, 56, (425, 426, 427, 57, 58), 435),
    "aarch64": (0xC00000B7, 198, 199, 220, (425, 426, 427), 435),
}


class LaunchError(RuntimeError):
    """The isolation could not be set up: a verifier error, never a score."""


@dataclass
class RunResult:
    exit_code: int | None
    seconds: float
    timed_out: bool
    too_many_processes: bool
    killed: int
    log_tail: str
    foreign_after: list[str]


# -- the launcher process (root until it drops to the account) --------------------------------

def _seccomp() -> None:
    import ctypes
    import platform
    import socket
    import threading

    machine = platform.machine()
    if machine not in _FILTERS:
        raise RuntimeError(f"no seccomp filter for {machine}")
    arch, sys_socket, sys_socketpair, sys_clone, refused, sys_clone3 = _FILTERS[machine]
    load, jeq, jge, jset, ret = 0x20, 0x15, 0x35, 0x45, 0x06
    # Instructions with symbolic jump targets, resolved below (BPF jumps only forward).
    code = [(load, None, None, 4), (jeq, None, "kill", arch), (load, None, None, 0)]
    if machine == "x86_64":  # the x32 ABI's syscall numbers
        code.append((jge, "eperm", None, 0x40000000))
    code += [(jeq, "eperm", None, number) for number in sorted((sys_socket, *refused))]
    code += [(jeq, "enosys", None, sys_clone3),  # glibc then falls back to clone()
             (jeq, "family", None, sys_socketpair), (jeq, "clone", None, sys_clone),
             (ret, None, None, 0x7FFF0000),
             "family", (load, None, None, 16),  # low 32 bits of the first argument
             (jeq, "allow", "eperm", _AF_UNIX),
             "clone", (load, None, None, 16),  # clone's flags: a thread, never a new process
             (jset, "allow", "eperm", _CLONE_THREAD),
             "allow", (ret, None, None, 0x7FFF0000),
             "eperm", (ret, None, None, 0x00050000 | _EPERM),
             "enosys", (ret, None, None, 0x00050000 | _ENOSYS),
             "kill", (ret, None, None, 0x80000000)]
    labels, rows = {}, []
    for item in code:
        if isinstance(item, str):
            labels[item] = len(rows)
        else:
            rows.append(item)
    code = [(op, 0 if jt is None else labels[jt] - i - 1, 0 if jf is None else labels[jf] - i - 1, k)
            for i, (op, jt, jf, k) in enumerate(rows)]

    class SockFilter(ctypes.Structure):
        _fields_ = [("code", ctypes.c_ushort), ("jt", ctypes.c_ubyte), ("jf", ctypes.c_ubyte), ("k", ctypes.c_uint)]

    class SockFprog(ctypes.Structure):
        _fields_ = [("len", ctypes.c_ushort), ("filter", ctypes.POINTER(SockFilter))]

    filters = (SockFilter * len(code))(*[SockFilter(*row) for row in code])
    program = SockFprog(len(code), filters)
    libc = ctypes.CDLL(None, use_errno=True)
    libc.prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
    if libc.prctl(38, 1, 0, 0, 0) != 0:  # PR_SET_NO_NEW_PRIVS
        raise OSError(ctypes.get_errno(), "PR_SET_NO_NEW_PRIVS failed")
    if libc.prctl(22, 2, ctypes.addressof(program), 0, 0) != 0:  # PR_SET_SECCOMP, SECCOMP_MODE_FILTER
        raise OSError(ctypes.get_errno(), "PR_SET_SECCOMP failed")
    for family in (socket.AF_INET, socket.AF_INET6, socket.AF_UNIX, socket.AF_NETLINK, socket.AF_PACKET):
        try:
            socket.socket(family, socket.SOCK_DGRAM).close()
        except PermissionError:
            continue
        raise RuntimeError(f"the seccomp filter did not refuse socket family {family}")
    try:
        socket.socketpair(socket.AF_INET)
    except PermissionError:
        pass
    else:
        raise RuntimeError("the seccomp filter did not refuse socketpair(AF_INET)")
    left, right = socket.socketpair()
    left.close()
    right.close()
    try:
        child = os.fork()
    except PermissionError:
        pass
    else:
        if child == 0:
            os._exit(0)
        raise RuntimeError("the seccomp filter did not refuse fork()")
    worker = threading.Thread(target=lambda: None)
    worker.start()  # threads still start (clone with CLONE_THREAD)
    worker.join()


def _launch(argv: list[str]) -> None:
    """Entry of the launcher: ``status_fd uid gid cpu_seconds cwd program [args...]``."""
    import resource

    status_fd, uid, gid, cpu_s = int(argv[0]), int(argv[1]), int(argv[2]), int(argv[3])
    cwd, program = argv[4], argv[5:]
    try:
        os.set_inheritable(status_fd, False)
        # No RLIMIT_NPROC (see the module docstring): the seccomp filter refuses new processes.
        for limit, value in ((resource.RLIMIT_CORE, 0), (resource.RLIMIT_FSIZE, 256 << 20),
                             (resource.RLIMIT_AS, 4 << 30), (resource.RLIMIT_CPU, cpu_s),
                             (resource.RLIMIT_NOFILE, 1024)):
            resource.setrlimit(limit, (value, value))
        with open("/proc/self/oom_score_adj", "w") as handle:
            handle.write("1000")
        os.setgroups([])
        os.setresgid(gid, gid, gid)
        os.setresuid(uid, uid, uid)
        if os.getresuid() != (uid, uid, uid) or os.getresgid() != (gid, gid, gid) or os.getgroups():
            raise RuntimeError(f"could not drop to the {ACCOUNT} account")
        _seccomp()
        os.umask(0o022)
        os.chdir(cwd)
        os.execve(program[0], program, os.environ)
    except BaseException as exc:  # reported to the parent, which raises LaunchError
        try:
            os.write(status_fd, f"{type(exc).__name__}: {exc}".encode("utf-8", "replace")[:2000])
        finally:
            os._exit(70)


# -- the parent (verify.py, root) ---------------------------------------------------------------

def account() -> pwd.struct_passwd:
    return pwd.getpwnam(ACCOUNT)


def _unlisted_group(entry: str) -> dict[str, str] | None:
    """The status of a thread group whose task directory cannot be listed, if it may still have a
    live thread. gVisor cannot list the task directory of a group whose leader has exited while
    another thread runs on; there the group's own status, a zombie that still counts more than one
    thread, stands for it."""
    try:
        with open(f"/proc/{entry}/status") as handle:
            fields = dict(line.split(":", 1) for line in handle if ":" in line)
    except OSError:
        return None
    state = fields.get("State", "").split()
    if state and state[0] in ("Z", "X") and int((fields.get("Threads") or "1").strip() or 1) < 2:
        return None
    return fields


def account_pids(uid: int) -> list[int]:
    """Thread groups with a live thread whose real, effective or saved uid is the account's. Every
    thread is looked at, not only the group leader: a leader that ended with SYS_exit is a zombie
    while its sibling threads keep running, and SIGKILL to its tgid kills them."""
    found = []
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            tids = os.listdir(f"/proc/{entry}/task")
        except OSError:
            fields = _unlisted_group(entry)
            if fields is not None and str(uid) in fields.get("Uid", "").split()[:3]:
                found.append(int(entry))
            continue
        for tid in tids:
            try:
                with open(f"/proc/{entry}/task/{tid}/status") as handle:
                    fields = dict(line.split(":", 1) for line in handle if ":" in line)
            except OSError:
                continue
            state = fields.get("State", "").split()
            if state and state[0] in ("Z", "X"):
                continue
            if str(uid) in fields.get("Uid", "").split()[:3]:
                found.append(int(entry))
                break
    return found


def kill_account(uid: int) -> int:
    """SIGKILL every thread group of the account until none is left; return how many were alive
    the first time."""
    first = None
    for _ in range(600):
        pids = account_pids(uid)
        if first is None:
            first = len(pids)
        if not pids:
            return first
        for pid in pids:
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        time.sleep(0.05)
    raise RuntimeError(f"threads of uid {uid} survive SIGKILL: {account_pids(uid)}")


def _non_root() -> list[tuple[int, int, str]]:
    """(pid, its highest uid, its name) of every thread group with a live thread that has a real,
    effective, saved or file-system uid other than root's."""
    found = []
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            tids = os.listdir(f"/proc/{entry}/task")
        except OSError:
            fields = _unlisted_group(entry)
            if fields is not None:
                uids = {int(u) for u in fields.get("Uid", "").split()[:4]}
                if uids - {0}:
                    found.append((int(entry), max(uids), fields.get("Name", "").strip()))
            continue
        uids, name = set(), ""
        for tid in tids:
            try:
                with open(f"/proc/{entry}/task/{tid}/status") as handle:
                    fields = dict(line.split(":", 1) for line in handle if ":" in line)
            except OSError:
                continue
            state = fields.get("State", "").split()
            if state and state[0] in ("Z", "X"):
                continue
            uids.update(int(u) for u in fields.get("Uid", "").split()[:4])
            name = name or fields.get("Name", "").strip()
        if uids - {0}:
            found.append((int(entry), max(uids), name))
    return found


def _kill_non_root(timeout_s: float) -> list[tuple[int, str]]:
    """SIGKILL every process that is not root's until none has appeared for QUIET_S seconds;
    return (uid, name) of each one killed."""
    killed, quiet_since, deadline = {}, None, time.monotonic() + timeout_s
    while True:
        now = time.monotonic()
        alive = _non_root()
        if alive:
            quiet_since = None
            for pid, uid, name in alive:
                try:
                    os.kill(pid, signal.SIGKILL)
                    killed[pid] = (uid, name)
                except ProcessLookupError:
                    pass
        elif quiet_since is None:
            quiet_since = now
        elif now - quiet_since >= QUIET_S:
            return sorted(killed.values())
        if now > deadline:
            raise LaunchError(f"processes of other accounts keep running: {[f'{u}:{n}' for _, u, n in alive]}")
        time.sleep(0.1)


def quiet_container(timeout_s: float = 120.0) -> list[str]:
    """Stop the desktop and every process that is not root's (see the module docstring); return
    'uid:name' of each process killed."""
    supervisors = []
    for entry in os.listdir("/proc"):
        if entry.isdigit():
            try:
                with open(f"/proc/{entry}/status") as handle:
                    fields = dict(line.split(":", 1) for line in handle if ":" in line)
            except OSError:
                continue
            if fields.get("Name", "").strip().startswith("supervisord") and set(fields.get("Uid", "").split()) == {"0"}:
                supervisors.append(int(entry))
    programs = os.path.lexists(SUPERVISOR_PROGRAMS) and stat.S_ISDIR(os.lstat(SUPERVISOR_PROGRAMS).st_mode)
    confs = sorted(SUPERVISOR_PROGRAMS.glob("*.conf")) if programs else []
    if supervisors and confs:
        aside = Path(tempfile.mkdtemp(prefix="supervisor-programs-", dir=SUPERVISOR_PROGRAMS.parent))
        for conf in confs:
            os.rename(conf, aside / conf.name)
        for pid in supervisors:
            os.kill(pid, signal.SIGHUP)
    return [f"{uid}:{name}" for uid, name in _kill_non_root(timeout_s)]


def remove_account_files(uid: int) -> int:
    """Delete what the account left at the top of the world-writable directories (its processes
    are dead). Entries are judged by lstat; shutil.rmtree never follows links."""
    import shutil

    removed = 0
    for top in SHARED_TMP:
        try:
            entries = list(os.scandir(top))
        except OSError:
            continue
        for entry in entries:
            try:
                info = entry.stat(follow_symlinks=False)
                if info.st_uid != uid:
                    continue
                if stat.S_ISDIR(info.st_mode):
                    shutil.rmtree(entry.path)
                else:
                    os.unlink(entry.path)
                removed += 1
            except OSError:
                continue
    return removed


def _drain(fd: int, tail: bytearray, limit: int) -> None:
    with os.fdopen(fd, "rb", buffering=0) as stream:
        while chunk := stream.read(65536):
            tail += chunk
            del tail[:-limit]


def run(cwd: Path, program: list[str], home: Path, time_limit_s: float) -> RunResult:
    """Run ``program`` in ``cwd`` as the account, stopped after ``time_limit_s`` seconds of wall
    time, each of its processes after as many seconds of CPU; every process of the account is dead
    when this returns."""
    user = account()
    env = {
        "PATH": PATH,
        "HOME": str(home),
        "USER": user.pw_name,
        "LOGNAME": user.pw_name,
        "SHELL": "/bin/bash",
        "LANG": "C.UTF-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        **{name: str(THREADS) for name in THREAD_VARIABLES},
    }
    if not _SOURCE:
        raise LaunchError("the launcher source was not read at import")
    kill_account(user.pw_uid)
    status_read, status_write = os.pipe()
    log_read, log_write = os.pipe()
    bootstrap = _SOURCE + "\n\n_launch(sys.argv[1:])\n"
    started = time.monotonic()
    try:
        proc = subprocess.Popen(
            [sys.executable, "-I", "-S", "-c", bootstrap, str(status_write), str(user.pw_uid),
             str(user.pw_gid), str(int(time_limit_s) + 1), str(cwd), *program],
            stdin=subprocess.DEVNULL, stdout=log_write, stderr=log_write, close_fds=True,
            pass_fds=(status_write,), cwd="/", env=env, start_new_session=True,
        )
    finally:
        os.close(status_write)
        os.close(log_write)
    tail = bytearray()
    reader = threading.Thread(target=_drain, args=(log_read, tail, 4000), daemon=True)
    reader.start()
    with os.fdopen(status_read, "rb") as status:
        failure = status.read()  # empty once the program is executing: the pipe is close-on-exec
    if failure:
        proc.wait()
        kill_account(user.pw_uid)
        raise LaunchError(failure.decode("utf-8", "replace"))
    timed_out = too_many = False
    deadline = started + time_limit_s
    while True:  # wait for the program, every 0.25 s counting the account's processes
        try:
            proc.wait(timeout=max(0.0, min(0.25, deadline - time.monotonic())))
            break
        except subprocess.TimeoutExpired:
            if time.monotonic() >= deadline:
                timed_out = True
                break
            if len(account_pids(user.pw_uid)) > MAX_PROCESSES:
                too_many = True
                break
    seconds = time.monotonic() - started
    killed = kill_account(user.pw_uid)
    remove_account_files(user.pw_uid)
    proc.wait()
    reader.join(timeout=30)
    foreign = [f"{uid}:{name}" for uid, name in _kill_non_root(60.0) if uid != user.pw_uid]
    return RunResult(exit_code=None if timed_out or too_many else proc.returncode,
                     seconds=round(seconds, 2), timed_out=timed_out, too_many_processes=too_many,
                     killed=killed, log_tail=bytes(tail).decode("utf-8", "replace"),
                     foreign_after=foreign)


# -- directories and files -------------------------------------------------------------------------

def hand_over(path: Path, owner: pwd.struct_passwd, mode: int) -> Path:
    """Give a directory root has just made to the account, through its descriptor."""
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fchown(fd, owner.pw_uid, owner.pw_gid)
        os.fchmod(fd, mode)
    finally:
        os.close(fd)
    return path


def read_files(directory: Path, names: tuple[str, ...], limit: int, owner_uid: int | None,
               below: tuple[str, ...] = ()) -> dict[str, tuple[bytes | None, str | None]]:
    """Read each name in directory/below[0]/below[1]/...: directory is opened, then each step of
    ``below`` through the previous step's descriptor, all with O_DIRECTORY|O_NOFOLLOW|O_NONBLOCK, so
    a step that is missing, a link, a FIFO or anything but a directory makes every name (None, why).
    Each name is then opened through the last descriptor with O_NOFOLLOW|O_NONBLOCK, and fstat must
    show a regular file of at most ``limit`` bytes with one link, owned by owner_uid when given. A
    link, directory, FIFO or anything else is (None, why), as is a missing file."""
    result: dict[str, tuple[bytes | None, str | None]] = {}
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    try:
        dir_fd = os.open(directory, flags)
    except OSError as exc:
        return {name: (None, f"output directory unusable ({exc.strerror})") for name in names}
    for step in below:
        try:
            next_fd = os.open(step, flags, dir_fd=dir_fd)
        except OSError as exc:
            os.close(dir_fd)
            return {name: (None, f"output directory {step} unusable ({exc.strerror})") for name in names}
        os.close(dir_fd)
        dir_fd = next_fd
    try:
        for name in names:
            try:
                fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=dir_fd)
            except FileNotFoundError:
                result[name] = (None, "missing")
                continue
            except OSError as exc:
                result[name] = (None, f"not a readable regular file ({exc.strerror})")
                continue
            try:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode):
                    result[name] = (None, "not a regular file")
                elif owner_uid is not None and info.st_uid != owner_uid:
                    result[name] = (None, f"owned by uid {info.st_uid}")
                elif info.st_nlink != 1:
                    result[name] = (None, "has other links")
                elif info.st_size > limit:
                    result[name] = (None, f"larger than {limit} bytes")
                else:
                    chunks, size = [], 0
                    while size <= limit and (chunk := os.read(fd, 1 << 20)):
                        chunks.append(chunk)
                        size += len(chunk)
                    data = b"".join(chunks)
                    result[name] = (None, f"larger than {limit} bytes") if size > limit else (data, None)
            finally:
                os.close(fd)
    finally:
        os.close(dir_fd)
    return result
