"""Run a command on the submission's behalf as an unprivileged account, offline, under a time
limit: the submitted R scripts for the rerun, and poppler on the submitted report.pdf.

The verifier (verify.py, root) never imports or runs agent code in its own process. It starts
a launcher (``python -I -S`` running ``_launch`` below, root code from this stage directory),
which, before it executes ``bash -c``:

- raises its OOM score to 1000, so that under memory pressure the kernel kills the rerun, not
  the verifier, turns core dumps off and caps the account at MAX_PROCESSES processes;
- drops every group and becomes the account ``rerun`` (created by the Task's image), which owns
  the rerun's output/, home and temporary directories and nothing else: it cannot read this
  stage directory (0700, root), which holds the hidden plan's reference results, or write the
  rerun's input/ copy, the interpreter, R, or the verifier's result directory, all root's;
- sets no_new_privs, so no setuid program gives it more, and installs a seccomp filter,
  inherited by everything it starts, that refuses every socket but AF_UNIX (so no network:
  the verifier's Sandbox itself has open egress, and v1.1's reference archive and its password
  are public) and io_uring, which can make sockets. Forked R workers (parallel::mclapply)
  talk over pipes and keep working; socket clusters (PSOCK, future's multisession) cannot.

The account's processes are all killed, by uid, as soon as bash exits or the time limit
passes, every live thread counted (a thread group whose leader has exited is still killed);
the parent then reads the files the command left, without following links.

The launcher's code is this module's source as the verifier read it when it started, before
any account process ran, passed with ``-c``: a launcher never imports from a directory.
The verifier's container boots the base image's desktop (supervisord: Xvnc :1 without -auth, a
GNOME session as the desktop user, the system D-Bus, PulseAudio, noVNC), whose sockets an
AF_UNIX-only account could still reach: through the X server it could type a command into the
desktop and so start a process of the desktop user, outside its filter and its uid, with network
access, that outlives the run. Before every run ``quiet_container`` stops all of it: supervisord
(root, PID 1) is reloaded with no programs and every process that is not root's is killed until
none has been seen for QUIET_S seconds. After the run, once the account's threads are dead, a
live process of any other account can only have come from the run: it is killed and ``run``
raises OtherAccounts, which verify.py scores 0 with the reason.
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

ACCOUNT = "rerun"
PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
# The contract's runtime, as the image sets it for the agent: one BLAS/OpenMP thread, locale C,
# UTC, and mclapply's default worker count at the Task's 4 CPUs.
RUNTIME_ENV = {
    "OMP_NUM_THREADS": "1",
    "OPENBLAS_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
    "MC_CORES": "4",
    "LANG": "C",
    "LC_ALL": "C",
    "TZ": "UTC",
}
MAX_PROCESSES = 1024
LOG_HEAD, LOG_TAIL = 4000, 8000
try:  # read once, when the verifier imports this module (the launcher runs it from -c)
    _SOURCE = Path(__file__).read_text(encoding="utf-8")
except NameError:
    _SOURCE = None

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
    """Entry of the launcher: ``status_fd uid gid work_dir command``."""
    import resource

    status_fd, uid, gid, work_dir, command = int(argv[0]), int(argv[1]), int(argv[2]), argv[3], argv[4]
    try:
        os.set_inheritable(status_fd, False)
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        resource.setrlimit(resource.RLIMIT_NPROC, (MAX_PROCESSES, MAX_PROCESSES))
        with open("/proc/self/oom_score_adj", "w") as handle:
            handle.write("1000")
        os.setgroups([])
        os.setresgid(gid, gid, gid)
        os.setresuid(uid, uid, uid)
        if os.getresuid() != (uid, uid, uid) or os.getresgid() != (gid, gid, gid) or os.getgroups():
            raise RuntimeError(f"could not drop to the {ACCOUNT} account")
        _seccomp()
        os.umask(0o022)
        os.chdir(work_dir)
        os.execve("/bin/bash", ["bash", "-c", command], os.environ)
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
    """Thread groups (by tgid) with a live thread whose real, effective or saved uid is the
    account's. Every thread is looked at (/proc/<pid>/task/*), not only the group leader: a
    leader that ended with SYS_exit is a zombie while its sibling threads keep running, and
    SIGKILL to its tgid kills them. Groups whose threads are all zombies, already dead and
    waiting for their parent, are left out."""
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
    """SIGKILL every thread group of the account until no live thread of it is left; returns
    how many groups were alive the first time (left running after bash exited, or bash and its
    tree at the time limit). Nothing is read before this returns."""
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


SUPERVISOR_PROGRAMS = Path("/etc/supervisor/conf.d")  # the base image's desktop programs
QUIET_S = 3.0  # no process of another account for this long counts as stopped
_EVIDENCE: dict = {"stopped": [], "listening": None}


class OtherAccounts(RuntimeError):
    """A process of an account other than root's was alive after a run. The desktop and every
    other process were stopped before it, so only the run can have started it: a score of 0."""

    def __init__(self, processes: list[str]):
        super().__init__(f"processes of other accounts appeared during the run: {processes}")
        self.processes = processes


def _live_groups() -> list[tuple[int, set[int], str]]:
    """(thread group, the real/effective/saved/filesystem uids of its live threads, command name)
    of every thread group with a live thread; threads are read from /proc/<pid>/task/, so a group
    whose leader thread has exited while another runs counts."""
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
                if uids:
                    found.append((int(entry), uids, fields.get("Name", "").strip()))
            continue
        uids: set[int] = set()
        name = ""
        for tid in tids:
            try:
                with open(f"/proc/{entry}/task/{tid}/status") as handle:
                    fields = dict(line.split(":", 1) for line in handle if ":" in line)
            except OSError:
                continue
            state = fields.get("State", "").split()
            if state and state[0] in ("Z", "X"):
                continue
            uids |= {int(u) for u in fields.get("Uid", "").split()[:4]}
            name = name or fields.get("Name", "").strip()
        if uids:
            found.append((int(entry), uids, name))
    return found


def _kill_non_root(timeout_s: float) -> list[str]:
    """SIGKILL every thread group with a live thread that is not root's until none has been seen
    for QUIET_S seconds; returns 'uid:name' of each one killed."""
    killed: dict[int, str] = {}
    quiet_since, deadline = None, time.monotonic() + timeout_s
    while True:
        now = time.monotonic()
        alive = [group for group in _live_groups() if group[1] != {0}]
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
            raise LaunchError("processes of other accounts keep running: "
                              f"{[f'{max(u)}:{n}' for _, u, n in alive]}")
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
    supervisord keeps PID 1 (the container ends with it), so its program directory is emptied
    into a new directory beside it and it is reloaded (SIGHUP), which stops its programs and
    starts none; processes they left (D-Bus-activated services, the terminal loop) are killed by
    uid. Returns 'uid:name' of each process killed."""
    supervisors = [pid for pid, uids, name in _live_groups()
                   if uids == {0} and name.startswith("supervisord")]
    programs = os.path.lexists(SUPERVISOR_PROGRAMS) and stat.S_ISDIR(os.lstat(SUPERVISOR_PROGRAMS).st_mode)
    confs = sorted(SUPERVISOR_PROGRAMS.glob("*.conf")) if programs else []
    if supervisors and confs:
        aside = Path(tempfile.mkdtemp(prefix="supervisor-programs-", dir=SUPERVISOR_PROGRAMS.parent))
        for conf in confs:
            os.rename(conf, aside / conf.name)
        for pid in supervisors:
            os.kill(pid, signal.SIGHUP)
    stopped = _kill_non_root(timeout_s)
    _EVIDENCE["stopped"].extend(stopped)
    if _EVIDENCE["listening"] is None:
        _EVIDENCE["listening"] = listening_unix_sockets()
    return stopped


def evidence() -> dict:
    """For the result: how many processes the desktop shutdown killed (before every run), which,
    and the AF_UNIX sockets still accepting connections when the first run started."""
    return {"desktop_processes_stopped": len(_EVIDENCE["stopped"]),
            "desktop_stopped_before_runs": sorted(set(_EVIDENCE["stopped"])),
            "unix_sockets_listening_at_first_run": _EVIDENCE["listening"] or []}


def _drain(fd: int, head: bytearray, tail: bytearray) -> None:
    with os.fdopen(fd, "rb", buffering=0) as stream:
        while chunk := stream.read(65536):
            if len(head) < LOG_HEAD:
                head += chunk[: LOG_HEAD - len(head)]
            tail += chunk
            del tail[:-LOG_TAIL]


def run(work_dir: Path, command: str, home: Path, tmp_dir: Path, time_limit_s: float,
        extra_env: dict[str, str] | None = None) -> RunResult:
    """Run ``bash -c command`` in ``work_dir`` as the account with a fresh environment (nothing
    of the verifier's, its Judge token included); kill all its processes after."""
    user = account()
    quiet_container()
    env = {
        "PATH": PATH,
        "HOME": str(home),
        "TMPDIR": str(tmp_dir),
        "TMP": str(tmp_dir),
        "TEMP": str(tmp_dir),
        "USER": user.pw_name,
        "LOGNAME": user.pw_name,
        "SHELL": "/bin/bash",
        **RUNTIME_ENV,
        **(extra_env or {}),
    }
    status_read, status_write = os.pipe()
    log_read, log_write = os.pipe()
    if not _SOURCE:
        raise LaunchError("the launcher source was not read at import")
    bootstrap = _SOURCE + "\n\n_launch(sys.argv[1:])\n"
    started = time.monotonic()
    try:
        proc = subprocess.Popen(
            [sys.executable, "-I", "-S", "-c", bootstrap, str(status_write),
             str(user.pw_uid), str(user.pw_gid), str(work_dir), command],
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
    killed = kill_account(user.pw_uid)
    foreign = _kill_non_root(60.0)
    proc.wait()
    reader.join(timeout=30)
    if foreign:
        raise OtherAccounts(foreign)
    return RunResult(
        exit_code=None if timed_out else proc.returncode,
        seconds=round(seconds, 1),
        timed_out=timed_out,
        killed=killed,
        log_head=head.decode("utf-8", "replace"),
        log_tail=tail.decode("utf-8", "replace"),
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
