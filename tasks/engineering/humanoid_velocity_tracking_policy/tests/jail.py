"""Start the submitted policy in a jailed child process and talk to it over two pipes.

The verifier never imports or runs agent code in its own processes. Every Policy instance (the
API smoke test, sweep 1, sweep 2) lives in a fresh child, started by a launcher: the Isaac Sim
interpreter running ``python -I -S -c <this module's source>``, root code read by the verifier
before any agent code ran (a launcher never imports from a directory). Before it executes the
policy server, the launcher

- turns core dumps off and raises its OOM score to 1000, so that under memory pressure the
  kernel kills the policy, not the simulator or the verifier;
- drops every group and becomes the account ``policyrunner`` (created by the Task's image), which
  owns only its fresh $HOME: it cannot read the verifier's stage directory (root's alone) or
  write the interpreter, its site-packages, the verifier's results or /logs/verifier;
- caps the account's processes and threads (RLIMIT_NPROC) and gives it the lowest CPU priority
  (nice 19, with RLIMIT_NICE 0 so it cannot raise it again, and its session's autogroup at 19
  where the kernel groups by session), so that its processes cannot starve the simulator;
- sets no_new_privs, so no setuid program gives it more, and installs a seccomp filter, inherited
  by everything it starts, that refuses every socket but AF_UNIX (no network: the verifier's
  Sandbox has open egress) and io_uring, which can make sockets.

The child keeps the GPU (the device nodes are world-usable), reads requests on fd 3 and writes
responses on fd 4; its stdout and stderr go to a pipe the parent reads up to LOG_READ_CAP bytes,
keeping the head and tail, and then closes, so that further writes fail. When the parent is done
with a child, every process of the account is killed (every thread group with a live thread of
it), so nothing it started outlives it.

The verifier's container boots the image's desktop (supervisord: Xvnc :1 without -auth, a GNOME
session with its D-Bus buses, the system bus, PulseAudio, noVNC), whose sockets an AF_UNIX-only
account could still reach: through the X server it could type a command into the desktop and so
start a process of the desktop account, outside the filter, with network access and beyond the
cleanup. ``quiet_container`` stops all of it before the first process of the account: supervisord
is reloaded with no programs and every process that is not root's is killed until none is left.
A process of another account found after a child (``kill_non_root``) can only have come from it.
"""

from __future__ import annotations

import os
import pwd
import select
import signal
import subprocess
import sys  # for the bootstrap that runs this file's text in the child
import threading
import time
from pathlib import Path

ACCOUNT = "policyrunner"
PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
LIBRARY_PATH = "/opt/isaac-python/cuda-link"  # the image's libcuda.so / libnvidia-ml.so links (its ENV)
THREADS = 16  # the Task's CPUs; the image sets the same thread variables for the agent
THREAD_VARIABLES = ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS")
NPROC_LIMIT = 4096  # processes and threads of the account; torch starts a few dozen
LOG_HEAD, LOG_TAIL = 4000, 8000
LOG_READ_CAP = 64 << 20  # bytes of the child's stdout and stderr read before the pipe is closed
NICE = 19
SUPERVISOR_PROGRAMS = Path("/etc/supervisor/conf.d")  # the base image's desktop programs
QUIET_S = 3.0  # no process of another account for this long counts as stopped
REQUEST_FD, RESPONSE_FD = 3, 4
PIPE_BYTES = 1 << 20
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
    """The jail could not be set up: a verifier error, never a score."""


class ChildGone(RuntimeError):
    """The child closed its response pipe or did not answer in time: the policy's failure."""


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


def _launch(argv: list[str]) -> None:
    """Entry of the launcher: ``status_fd request_fd response_fd uid gid home python server``."""
    import ctypes  # noqa: F401 - imported while still root, for _seccomp
    import fcntl
    import platform  # noqa: F401
    import resource
    import socket  # noqa: F401

    status_fd = int(argv[0])
    try:
        # Move the three pipes above every fixed number first, so that putting the request and
        # response pipes on 3 and 4 never overwrites another of them.
        status_fd = fcntl.fcntl(int(argv[0]), fcntl.F_DUPFD_CLOEXEC, 100)
        request = fcntl.fcntl(int(argv[1]), fcntl.F_DUPFD_CLOEXEC, 100)
        response = fcntl.fcntl(int(argv[2]), fcntl.F_DUPFD_CLOEXEC, 100)
        for fd in argv[:3]:
            os.close(int(fd))
        os.dup2(request, REQUEST_FD, inheritable=True)
        os.dup2(response, RESPONSE_FD, inheritable=True)
        os.close(request)
        os.close(response)
        uid, gid, home, python, server = int(argv[3]), int(argv[4]), argv[5], argv[6], argv[7]
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        resource.setrlimit(resource.RLIMIT_NPROC, (NPROC_LIMIT, NPROC_LIMIT))
        resource.setrlimit(resource.RLIMIT_NICE, (0, 0))
        os.setpriority(os.PRIO_PROCESS, 0, NICE)
        if os.getpriority(os.PRIO_PROCESS, 0) != NICE:
            raise RuntimeError("could not lower the CPU priority")
        try:  # the session's autogroup, which the kernel weighs as one task where it groups by session
            with open("/proc/self/autogroup", "w") as handle:
                handle.write(str(NICE))
        except OSError:
            pass
        with open("/proc/self/oom_score_adj", "w") as handle:
            handle.write("1000")
        os.setgroups([])
        os.setresgid(gid, gid, gid)
        os.setresuid(uid, uid, uid)
        if os.getresuid() != (uid, uid, uid) or os.getresgid() != (gid, gid, gid) or os.getgroups():
            raise RuntimeError("could not drop to the policyrunner account")
        _seccomp()
        os.umask(0o077)
        os.chdir(home)
        os.execve(python, [python, "-I", "-B", "-c", server], os.environ)
    except BaseException as exc:  # reported to the parent, which raises LaunchError
        try:
            os.write(status_fd, f"{type(exc).__name__}: {exc}".encode("utf-8", "replace")[:2000])
        finally:
            os._exit(70)


# -- the parent (root) --------------------------------------------------------------------------

def account() -> pwd.struct_passwd:
    return pwd.getpwnam(ACCOUNT)


def account_pids(uid: int) -> list[int]:
    """Thread groups with a live thread whose real, effective or saved uid is the account's.
    Every thread is looked at, not only the group leader: a leader that ended with SYS_exit is a
    zombie while its sibling threads keep running, and SIGKILL to its tgid kills them. gVisor
    cannot list the task directory of such a group; there the group's own status, a zombie that
    still counts more than one thread, stands for it."""
    found = []
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            tids = os.listdir(f"/proc/{entry}/task")
        except OSError:
            try:
                with open(f"/proc/{entry}/status") as handle:
                    fields = dict(line.split(":", 1) for line in handle if ":" in line)
            except OSError:
                continue
            state = fields.get("State", "").split()
            threads = int((fields.get("Threads") or "1").strip() or 1)
            if state and state[0] in ("Z", "X") and threads < 2:
                continue
            if str(uid) in fields.get("Uid", "").split()[:3]:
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
    """SIGKILL every thread group of the account until none is left; returns how many there were."""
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


def _drain(fd: int, head: bytearray, tail: bytearray, state: dict) -> None:
    """Keep the head and tail of what the child writes, reading at most LOG_READ_CAP bytes; then
    close the pipe, so that the child's further writes fail instead of costing the parent's time."""
    read = 0
    with os.fdopen(fd, "rb", buffering=0) as stream:
        while chunk := stream.read(65536):
            read += len(chunk)
            if len(head) < LOG_HEAD:
                head += chunk[: LOG_HEAD - len(head)]
            tail += chunk
            del tail[:-LOG_TAIL]
            if read >= LOG_READ_CAP:
                state["truncated"] = True
                break
    state["bytes"] = read


def _processes() -> list[tuple[int, set[int], str]]:
    """(pid, real/effective/saved uids, name) of every live thread group (zombies left out)."""
    found = []
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            with open(f"/proc/{entry}/status") as handle:
                fields = dict(line.split(":", 1) for line in handle if ":" in line)
        except OSError:
            continue
        state = fields.get("State", "").split()
        if state and state[0] in ("Z", "X"):
            continue
        uids = {int(u) for u in fields.get("Uid", "").split()[:3]}
        found.append((int(entry), uids, fields.get("Name", "").strip()))
    return found


def kill_non_root(timeout_s: float = 60.0) -> list[str]:
    """SIGKILL every process that is not root's until none has appeared for QUIET_S seconds;
    returns 'uid:name' of each one killed."""
    killed, quiet_since, deadline = {}, None, time.monotonic() + timeout_s
    while True:
        now = time.monotonic()
        alive = [p for p in _processes() if p[1] != {0}]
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


def quiet_container(timeout_s: float = 120.0) -> list[str]:
    """Stop the desktop and every process that is not root's. supervisord keeps running (PID 1
    under Docker, where the container ends with it): its program directory is moved aside and it
    is reloaded (SIGHUP), which stops its programs and starts none; what they left (D-Bus-activated
    services, the session's helpers) is killed by uid. Returns what was killed."""
    import tempfile

    supervisors = [pid for pid, uids, name in _processes() if uids == {0} and name.startswith("supervisord")]
    programs = os.path.lexists(SUPERVISOR_PROGRAMS) and os.path.isdir(SUPERVISOR_PROGRAMS) \
        and not os.path.islink(SUPERVISOR_PROGRAMS)
    confs = sorted(SUPERVISOR_PROGRAMS.glob("*.conf")) if programs else []
    if supervisors and confs:
        aside = Path(tempfile.mkdtemp(prefix="supervisor-programs-", dir=SUPERVISOR_PROGRAMS.parent))
        for conf in confs:
            os.rename(conf, aside / conf.name)
        for pid in supervisors:
            os.kill(pid, signal.SIGHUP)
    return kill_non_root(timeout_s)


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


class CpuMeter:
    """CPU time (user + system) used by the account's processes since the meter started: each
    live thread group's own time, kept per (pid, start time) so that a process that ends still
    counts with what it had used when last seen. ``sample`` scans /proc; call it every few seconds."""

    def __init__(self, uid: int):
        self.uid = uid
        self.tick = os.sysconf("SC_CLK_TCK")
        self.seen: dict[tuple[int, str], float] = {}

    def sample(self) -> float:
        for entry in os.listdir("/proc"):
            if not entry.isdigit():
                continue
            try:  # the real uid from status: a process can make /proc/<pid> root's (not dumpable)
                with open(f"/proc/{entry}/status") as handle:
                    uid_line = next((line for line in handle if line.startswith("Uid:")), "")
                if str(self.uid) not in uid_line.split()[1:4]:
                    continue
                with open(f"/proc/{entry}/stat") as handle:
                    fields = handle.read().rsplit(")", 1)[1].split()
            except (OSError, IndexError):
                continue
            # after the name: state is field 3, utime 14, stime 15, starttime 22 (1-based)
            used = (int(fields[11]) + int(fields[12])) / self.tick
            key = (int(entry), fields[19])
            self.seen[key] = max(self.seen.get(key, 0.0), used)
        return self.total()

    def total(self) -> float:
        return round(sum(self.seen.values()), 2)


def _grow(fd: int) -> None:
    try:
        import fcntl
        fcntl.fcntl(fd, 1031, PIPE_BYTES)  # F_SETPIPE_SZ
    except OSError:
        pass


class Child:
    """A running policy server: ``send`` a request, ``receive`` a response within a deadline."""

    def __init__(self, python: str, server_source: str, home: Path, env_extra: dict[str, str]):
        user = account()
        self.uid = user.pw_uid
        if account_pids(self.uid):
            raise LaunchError(f"processes of {ACCOUNT} are already running")
        env = {
            "PATH": PATH,
            "HOME": str(home),
            "TMPDIR": str(home / "tmp"),
            "USER": user.pw_name,
            "LOGNAME": user.pw_name,
            "LANG": "C.UTF-8",
            "PYTHONDONTWRITEBYTECODE": "1",
            "LD_LIBRARY_PATH": LIBRARY_PATH,
            **{name: str(THREADS) for name in THREAD_VARIABLES},
            **env_extra,
        }
        status_read, status_write = os.pipe()
        log_read, log_write = os.pipe()
        req_read, req_write = os.pipe()
        resp_read, resp_write = os.pipe()
        for fd in (req_write, resp_write):
            _grow(fd)
        if not _SOURCE:
            raise LaunchError("the launcher source was not read at import")
        bootstrap = _SOURCE + "\n\n_launch(sys.argv[1:])\n"

        self.started = time.monotonic()
        try:
            self.proc = subprocess.Popen(
                [python, "-I", "-S", "-c", bootstrap, str(status_write), str(req_read), str(resp_write),
                 str(user.pw_uid), str(user.pw_gid), str(home), python, server_source],
                stdin=subprocess.DEVNULL, stdout=log_write, stderr=log_write, close_fds=True,
                pass_fds=(status_write, req_read, resp_write), cwd="/", env=env,
                start_new_session=True,
            )
        finally:
            for fd in (status_write, log_write, req_read, resp_write):
                os.close(fd)
        self.head, self.tail, self.log_state = bytearray(), bytearray(), {"truncated": False}
        self._reader = threading.Thread(target=_drain, args=(log_read, self.head, self.tail, self.log_state),
                                        daemon=True)
        self._reader.start()
        with os.fdopen(status_read, "rb") as status:
            failure = status.read()  # empty once the server is executing: the pipe is close-on-exec
        if failure:
            self.proc.wait()
            os.close(req_write)
            os.close(resp_read)
            raise LaunchError(failure.decode("utf-8", "replace"))
        self.req = req_write
        self.resp = resp_read
        self.closed = False

    def send(self, data: bytes, deadline: float) -> None:
        view = memoryview(data)
        while view:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ChildGone("the policy did not read its input in time")
            _, ready, _ = select.select([], [self.req], [], remaining)
            if not ready:
                continue
            try:
                written = os.write(self.req, view)
            except BrokenPipeError:
                raise ChildGone("the policy process closed its input") from None
            view = view[written:]

    def receive(self, size: int, deadline: float) -> bytes:
        chunks, got = [], 0
        while got < size:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ChildGone("the policy did not answer in time")
            ready, _, _ = select.select([self.resp], [], [], remaining)
            if not ready:
                continue
            chunk = os.read(self.resp, min(size - got, 1 << 20))
            if not chunk:
                raise ChildGone("the policy process ended or closed its output")
            chunks.append(chunk)
            got += len(chunk)
        return b"".join(chunks)

    def close(self) -> dict[str, object]:
        """Kill every process of the account and report how the child ended."""
        if self.closed:
            return {}
        self.closed = True
        exit_code = self.proc.poll()
        killed = kill_account(self.uid)
        self.proc.wait()
        for fd in (self.req, self.resp):
            try:
                os.close(fd)
            except OSError:
                pass
        self._reader.join(timeout=30)
        return {
            "exit_code": exit_code,
            "killed_processes": killed,
            "log_truncated": bool(self.log_state.get("truncated")),
            "log_head": self.head.decode("utf-8", "replace"),
            "log_tail": self.tail.decode("utf-8", "replace"),
        }


def fresh_home(root: Path, name: str) -> Path:
    """A new, empty home owned by the account (0700), with its TMPDIR, under a root directory."""
    user = account()
    home = root / name
    os.mkdir(home, 0o700)
    os.chown(home, user.pw_uid, user.pw_gid)
    tmp = home / "tmp"
    os.mkdir(tmp, 0o700)
    os.chown(tmp, user.pw_uid, user.pw_gid)
    return home

