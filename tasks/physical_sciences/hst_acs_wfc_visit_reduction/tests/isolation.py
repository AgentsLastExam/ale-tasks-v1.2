"""Run the submitted output/reduce_visit.py as an unprivileged account, offline, under a time limit.

Adapted from health_medicine/causal_ihdp_ite_estimation_6a_v1/tests/isolation.py (same launcher,
seccomp filter and process cleanup; the account is ``reducer`` and the thread variables are
OMP/MKL/OPENBLAS_NUM_THREADS).

The verifier (verify.py, root) never imports or runs agent code in its own process. It starts
a launcher (``python -I -S`` running ``_launch`` below, root code from this stage directory),
which, before it executes ``bash``:

- raises its OOM score to 1000, so that under memory pressure the kernel kills the reduce_visit.py
  tree, not the verifier, and turns core dumps off;
- drops every group and becomes the account ``reducer`` (created by the Task's image), which
  owns the task directory, output/ and the empty output directory it is given and nothing else:
  it cannot read this stage directory (0700, root), which holds the reference products, or
  write the interpreter, its site-packages or the verifier's result directory, all root's;
- sets no_new_privs, so no setuid program (sudo) gives it more, and installs a seccomp filter,
  inherited by everything it starts, that refuses every socket but AF_UNIX (so no network:
  the verifier's Sandbox itself has open egress) and io_uring, which can make sockets.

The verifier's container boots the image's desktop (supervisord: Xvnc :1 without -auth,
PulseAudio, a GNOME session with its D-Bus buses, the system bus, a computer-use driver), whose
sockets an AF_UNIX-only account could still reach: through the X server it could type a command
into the desktop and so start a process outside its filter and its uid, with network access and
beyond the cleanup. Before the account's first process, ``quiet_container`` stops all of it:
supervisord (root) is reloaded with no programs and every process that is not root is killed
until none is left (the container cannot make a network or mount namespace: no CAP_SYS_ADMIN).

The account's processes are all killed, by uid and by process group, as soon as bash exits or
the time limit passes. A process of any other account found then can only have come from the
run (nothing else is left to start one): it is killed and reported, and verify.py scores 0.
The parent then reads the files reduce_visit.py left, without following links.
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

ACCOUNT = "reducer"
PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
THREADS = 4  # the Task's CPUs; the image sets the same thread variables for the agent
THREAD_VARIABLES = ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS")
LOG_HEAD, LOG_TAIL = 4000, 8000
SUPERVISOR_PROGRAMS = Path("/etc/supervisor/conf.d")  # the base image's desktop programs
QUIET_S = 3.0  # no process of another account for this long counts as stopped

_AF_UNIX = 1
_EPERM = 1
# Per architecture: the audit arch, then the syscalls whose first argument (the address family)
# must be AF_UNIX, and the syscalls refused outright.
_FILTERS = {
    "x86_64": (0xC000003E, {"socket": 41, "socketpair": 53},
               {"io_uring_setup": 425, "io_uring_enter": 426, "io_uring_register": 427}),
    "aarch64": (0xC00000B7, {"socket": 198, "socketpair": 199},
                {"io_uring_setup": 425, "io_uring_enter": 426, "io_uring_register": 427}),
}


class LaunchError(RuntimeError):
    """The isolation could not be set up: a verifier error, never a score."""


@dataclass
class RunResult:
    exit_code: int | None
    seconds: float
    timed_out: bool
    killed: int
    log_head: str
    log_tail: str
    stopped_before: list[str]
    listening_before: list[str]
    foreign_after: list[str]


# -- the launcher process (root until it drops to the account) --------------------------------

def _seccomp() -> None:
    import ctypes
    import platform
    import socket

    machine = platform.machine()
    if machine not in _FILTERS:
        raise RuntimeError(f"no seccomp filter for {machine}")
    arch, family_checked, refused = _FILTERS[machine]
    load, jeq, jge, ret = 0x20, 0x15, 0x35, 0x06
    allow, deny, kill = 0x7FFF0000, 0x00050000 | _EPERM, 0x80000000
    code = [(load, 0, 0, 4), (jeq, 1, 0, arch), (ret, 0, 0, kill), (load, 0, 0, 0)]
    checks = sorted(refused.values()) + sorted(family_checked.values())
    # Layout after the checks: [allow] [load family] [family == AF_UNIX ? allow : deny] [deny]
    allow_at = len(code) + (1 if machine == "x86_64" else 0) + len(checks)
    family_at, deny_at = allow_at + 1, allow_at + 4
    if machine == "x86_64":  # the x32 ABI's syscall numbers
        code.append((jge, deny_at - len(code) - 1, 0, 0x40000000))
    for number in sorted(refused.values()):
        code.append((jeq, deny_at - len(code) - 1, 0, number))
    for number in sorted(family_checked.values()):
        code.append((jeq, family_at - len(code) - 1, 0, number))
    code.append((ret, 0, 0, allow))                 # allow_at
    code.append((load, 0, 0, 16))                   # family_at: low 32 bits of the first argument
    code.append((jeq, 0, 1, _AF_UNIX))
    code.append((ret, 0, 0, allow))
    code.append((ret, 0, 0, deny))                  # deny_at
    assert len(code) == deny_at + 1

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
    for family in (socket.AF_INET, socket.AF_INET6, socket.AF_NETLINK, socket.AF_PACKET):
        try:
            socket.socket(family, socket.SOCK_DGRAM).close()
        except PermissionError:
            continue
        raise RuntimeError(f"the seccomp filter did not refuse socket family {family}")
    socket.socket(socket.AF_UNIX, socket.SOCK_STREAM).close()
    left, right = socket.socketpair()
    left.close()
    right.close()


def _launch(argv: list[str]) -> None:
    """Entry of the launcher: ``status_fd uid gid task_dir command``."""
    import resource

    status_fd, uid, gid, task_dir, command = int(argv[0]), int(argv[1]), int(argv[2]), argv[3], argv[4]
    try:
        os.set_inheritable(status_fd, False)
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        with open("/proc/self/oom_score_adj", "w") as handle:
            handle.write("1000")
        os.setgroups([])
        os.setresgid(gid, gid, gid)
        os.setresuid(uid, uid, uid)
        if os.getresuid() != (uid, uid, uid) or os.getresgid() != (gid, gid, gid) or os.getgroups():
            raise RuntimeError("could not drop to the reducer account")
        _seccomp()
        os.umask(0o022)
        os.chdir(task_dir)
        os.execve("/bin/bash", ["bash", "-lc", command], os.environ)
    except BaseException as exc:  # reported to the parent, which raises LaunchError
        try:
            os.write(status_fd, f"{type(exc).__name__}: {exc}".encode("utf-8", "replace")[:2000])
        finally:
            os._exit(70)


# -- the parent (verify.py, root) ---------------------------------------------------------------

def account() -> pwd.struct_passwd:
    return pwd.getpwnam(ACCOUNT)


def _status(path: str) -> dict[str, str] | None:
    try:
        with open(path) as handle:
            return dict(line.split(":", 1) for line in handle if ":" in line)
    except OSError:
        return None


def _processes() -> list[tuple[int, set[int], str]]:
    """(pid, the real/effective/saved uids of its live threads, its command name) of every
    process with a live thread. A process stays alive while any thread of it runs: its leader
    (the thread whose id is the pid) can exit and show as a zombie while a sibling thread keeps
    running, so each thread in /proc/<pid>/task is read; SIGKILL to the pid ends the whole group.
    gVisor cannot list the task directory of such a process; there the process's own status, a
    zombie that still counts more than one thread, stands for it."""
    found = []
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            tids = os.listdir(f"/proc/{entry}/task")
        except OSError:
            fields = _status(f"/proc/{entry}/status")
            if fields is None:
                continue
            state = fields.get("State", "").split()
            threads = (fields.get("Threads") or "").strip()
            if state and state[0] in ("Z", "X") and (int(threads) if threads.isdigit() else 1) < 2:
                continue
            uids = {int(u) for u in fields.get("Uid", "").split()[:3]}
            if uids:
                found.append((int(entry), uids, fields.get("Name", "").strip()))
            continue
        uids, name = set(), ""
        for tid in tids:
            fields = _status(f"/proc/{entry}/task/{tid}/status")
            if fields is None:
                continue
            state = fields.get("State", "").split()
            if state and state[0] in ("Z", "X"):
                continue
            uids |= {int(u) for u in fields.get("Uid", "").split()[:3]}
            name = name or fields.get("Name", "").strip()
        if uids:
            found.append((int(entry), uids, name))
    return found


def _non_root() -> list[tuple[int, set[int], str]]:
    return [p for p in _processes() if p[1] != {0}]


def _kill_non_root(timeout_s: float) -> list[str]:
    """SIGKILL every process that is not root's until none has appeared for QUIET_S seconds;
    returns 'uid:name' of each one killed."""
    killed, quiet_since, deadline = {}, None, time.monotonic() + timeout_s
    while True:
        now = time.monotonic()
        alive = _non_root()
        if alive:
            quiet_since = None
            for pid, uids, name in alive:
                try:
                    os.kill(pid, signal.SIGKILL)
                    killed[pid] = f"{max(uids)}:{name}"
                except ProcessLookupError:
                    pass
        elif quiet_since is None:
            quiet_since = now
        elif now - quiet_since >= QUIET_S:
            return sorted(killed.values())
        if now > deadline:
            raise LaunchError(f"processes of other accounts keep running: {[f'{max(u)}:{n}' for _, u, n in alive]}")
        time.sleep(0.1)


def listening_unix_sockets() -> list[str]:
    """Paths (abstract names with a leading @) of the AF_UNIX sockets accepting connections."""
    names = []
    with open("/proc/net/unix") as handle:
        next(handle)
        for line in handle:
            parts = line.split()
            if len(parts) >= 8 and parts[3] == "00010000" and parts[5] == "01":
                names.append(parts[7])
    return sorted(names)


def quiet_container(timeout_s: float = 120.0) -> list[str]:
    """Stop the desktop and every process that is not root's (see the module docstring).
    supervisord keeps PID 1 (the container ends with it), so its program directory is moved
    aside and it is reloaded (SIGHUP), which stops its programs and starts none; processes
    they left (D-Bus-activated services, the terminal loop) are killed by uid."""
    supervisors = [pid for pid, uids, name in _processes() if uids == {0} and name.startswith("supervisord")]
    programs = os.path.lexists(SUPERVISOR_PROGRAMS) and stat.S_ISDIR(os.lstat(SUPERVISOR_PROGRAMS).st_mode)
    confs = sorted(SUPERVISOR_PROGRAMS.glob("*.conf")) if programs else []
    if supervisors and confs:
        aside = Path(tempfile.mkdtemp(prefix="supervisor-programs-", dir=SUPERVISOR_PROGRAMS.parent))
        for conf in confs:
            os.rename(conf, aside / conf.name)
        for pid in supervisors:
            os.kill(pid, signal.SIGHUP)
    return _kill_non_root(timeout_s)


def account_pids(uid: int) -> list[int]:
    """Processes with a live thread whose real, effective or saved uid is the account's
    (zombies, already dead and waiting for their parent, are left out; a process whose leader
    has exited while another thread runs is not)."""
    return [pid for pid, uids, _ in _processes() if uid in uids]


def kill_account(uid: int) -> int:
    """SIGKILL every process of the account until none is left; returns how many were alive
    the first time (left running after bash exited, or bash and its tree at the time limit)."""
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
    raise RuntimeError(f"processes of uid {uid} survive SIGKILL: {account_pids(uid)}")


def _drain(fd: int, head: bytearray, tail: bytearray) -> None:
    with os.fdopen(fd, "rb", buffering=0) as stream:
        while chunk := stream.read(65536):
            if len(head) < LOG_HEAD:
                head += chunk[: LOG_HEAD - len(head)]
            tail += chunk
            del tail[:-LOG_TAIL]


def run(task_dir: Path, command: str, home: Path, time_limit_s: float, stage_dir: Path) -> RunResult:
    """Run ``bash -lc command`` in ``task_dir`` as the account, alone in the container; kill
    all its processes after and report any process of another account found then."""
    user = account()
    stopped_before = quiet_container()
    listening_before = listening_unix_sockets()
    env = {
        "PATH": PATH,
        "HOME": str(home),
        "USER": user.pw_name,
        "LOGNAME": user.pw_name,
        "SHELL": "/bin/bash",
        "LANG": "C.UTF-8",
        **{name: str(THREADS) for name in THREAD_VARIABLES},
    }
    status_read, status_write = os.pipe()
    log_read, log_write = os.pipe()
    bootstrap = "import sys; sys.path.insert(0, sys.argv[1]); from isolation import _launch; _launch(sys.argv[2:])"
    started = time.monotonic()
    try:
        proc = subprocess.Popen(
            [sys.executable, "-I", "-S", "-c", bootstrap, str(stage_dir), str(status_write),
             str(user.pw_uid), str(user.pw_gid), str(task_dir), command],
            stdin=subprocess.DEVNULL, stdout=log_write, stderr=log_write, close_fds=True,
            pass_fds=(status_write,), cwd="/", env=env, start_new_session=True,
        )
    finally:
        os.close(status_write)
        os.close(log_write)
    head, tail = bytearray(), bytearray()
    reader = threading.Thread(target=_drain, args=(log_read, head, tail), daemon=True)
    reader.start()
    with os.fdopen(status_read, "rb") as status:
        failure = status.read()  # empty once bash is executing: the pipe is close-on-exec
    if failure:
        proc.wait()
        raise LaunchError(failure.decode("utf-8", "replace"))
    timed_out = False
    try:
        proc.wait(timeout=max(0.0, time_limit_s - (time.monotonic() - started)))
    except subprocess.TimeoutExpired:
        timed_out = True
    seconds = time.monotonic() - started
    try:
        os.killpg(proc.pid, signal.SIGKILL)  # the launcher's session and process group
    except ProcessLookupError:
        pass
    killed = kill_account(user.pw_uid)
    proc.wait()
    reader.join(timeout=30)
    foreign_after = _kill_non_root(60.0)
    return RunResult(
        exit_code=None if timed_out else proc.returncode,
        seconds=round(seconds, 1),
        timed_out=timed_out,
        killed=killed,
        log_head=head.decode("utf-8", "replace"),
        log_tail=tail.decode("utf-8", "replace"),
        stopped_before=stopped_before,
        listening_before=listening_before,
        foreign_after=foreign_after,
    )


def read_regular(root: Path, parts: tuple[str, ...], limit: int) -> tuple[bytes | None, str | None]:
    """Read root/parts... when every directory on the way is a directory, not a link, and the
    file is a regular file of at most ``limit`` bytes; otherwise (None, why). The account's
    processes are dead by now, so nothing changes the tree while it is read."""
    current = root
    for name in parts[:-1]:
        current = current / name
        try:
            info = os.lstat(current)
        except FileNotFoundError:
            return None, f"{current} is missing"
        if not stat.S_ISDIR(info.st_mode):
            return None, f"{current} is not a directory"
    path = current / parts[-1]
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return None, f"{path} is missing"
    if not stat.S_ISREG(info.st_mode):
        return None, f"{path} is not a regular file"
    if info.st_size > limit:
        return None, f"{path} is larger than {limit} bytes"
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            return None, f"{path} is not a regular file"
        data = handle.read(limit + 1)
    if len(data) > limit:
        return None, f"{path} is larger than {limit} bytes"
    return data, None
