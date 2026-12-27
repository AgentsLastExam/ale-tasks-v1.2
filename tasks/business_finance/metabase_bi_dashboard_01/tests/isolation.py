"""Processes the verifier runs on the agent's data: H2 Recover as `mbrecover` and the verifier's
Metabase as `mbcheck` (dashboard.py). Adapted from physical_sciences/hst_acs_wfc_visit_reduction
(the desktop stop) and education_info/marc_remediation_folio_overlay (the launcher and its
seccomp filter).

The desktop. The verifier's container boots the base image's desktop (supervisord: Xvnc :1
without -auth on a world-writable socket, PulseAudio, a GNOME session with its D-Bus buses, the
system bus, noVNC). A process of either account could drive it: through the X server it could
type a command into the desktop and so start a process of the desktop user, with network access,
that outlives the account's cleanup. Before the first account process, quiet_container() stops
all of it: supervisord (root, PID 1, the container ends with it) is reloaded with its program
directory moved aside, so it stops its programs and starts none, and every process that is not
root's is killed until none has appeared for QUIET_S seconds (a runc container cannot make a
network or mount namespace: no CAP_SYS_ADMIN). After each account run, once that account's
processes are dead, sweep() kills and records every process that is not root's: nothing is left
to start one but the run, so verify.py scores 0 when any was found.

Recover. It parses the agent's file (H2 instantiates classes its metadata names), so it starts
through a launcher, ``python -I -S -c <this module's source as read at import>`` (nothing is
imported from a directory), which as root turns core dumps off, drops every group, becomes
mbrecover, sets no_new_privs and installs a seccomp filter, inherited by the JVM and everything it
starts, that refuses socket() for every address family, io_uring (which can make sockets) and the
x32 ABI, allows socketpair() only for AF_UNIX, and kills a call from another architecture; then it
execs Java. Recover only reads and writes files, and runs the same under the filter. The
verifier's Metabase serves its API on 127.0.0.1 and gets no filter; it runs only the questions
the verifier recreates.

Processes are counted per thread group with a live thread, whatever their leader's state: a leader
that exited is a zombie while its sibling threads keep running.
"""

from __future__ import annotations

import os
import signal
import stat
import sys
import tempfile
import time
from pathlib import Path

SUPERVISOR_PROGRAMS = Path("/etc/supervisor/conf.d")  # the base image's desktop programs
QUIET_S = 3.0  # no process of another account for this long counts as stopped
FOUND: list[str] = []  # "uid:name" of every process sweep() found, for verify.py
try:  # read once, when the verifier imports this module (the launcher runs it from -c)
    SOURCE = Path(__file__).read_text(encoding="utf-8")
except NameError:
    SOURCE = None

_AF_UNIX = 1
_EPERM = 1
# Per architecture: the audit arch, socket(), socketpair() and the syscalls refused outright.
_FILTERS = {
    "x86_64": (0xC000003E, 41, 53, (425, 426, 427)),
    "aarch64": (0xC00000B7, 198, 199, (425, 426, 427)),
}


class LaunchError(RuntimeError):
    """The isolation could not be set up: a verifier error, never a score."""


# -- the launcher process (root until it drops to the account) --------------------------------

def _seccomp() -> None:
    import ctypes
    import platform
    import socket

    machine = platform.machine()
    if machine not in _FILTERS:
        raise RuntimeError(f"no seccomp filter for {machine}")
    arch, sys_socket, sys_socketpair, refused = _FILTERS[machine]
    load, jeq, jge, ret = 0x20, 0x15, 0x35, 0x06
    allow, deny, kill = 0x7FFF0000, 0x00050000 | _EPERM, 0x80000000
    code = [(load, 0, 0, 4), (jeq, 1, 0, arch), (ret, 0, 0, kill), (load, 0, 0, 0)]
    denied = sorted((sys_socket, *refused))
    # Layout after the checks: [allow] [load family] [family == AF_UNIX ? allow : deny] [deny]
    allow_at = len(code) + (1 if machine == "x86_64" else 0) + len(denied) + 1
    family_at, deny_at = allow_at + 1, allow_at + 4
    if machine == "x86_64":  # the x32 ABI's syscall numbers
        code.append((jge, deny_at - len(code) - 1, 0, 0x40000000))
    for number in denied:
        code.append((jeq, deny_at - len(code) - 1, 0, number))
    code.append((jeq, family_at - len(code) - 1, 0, sys_socketpair))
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


def _launch(argv: list[str]) -> None:
    """Entry of the launcher: ``status_fd uid gid program [args...]``."""
    import resource

    status_fd, uid, gid, program = int(argv[0]), int(argv[1]), int(argv[2]), argv[3:]
    try:
        os.set_inheritable(status_fd, False)
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        os.setgroups([])
        os.setresgid(gid, gid, gid)
        os.setresuid(uid, uid, uid)
        if os.getresuid() != (uid, uid, uid) or os.getresgid() != (gid, gid, gid) or os.getgroups():
            raise RuntimeError("could not drop to the account")
        _seccomp()
        os.execve(program[0], program, os.environ)
    except BaseException as exc:  # reported to the parent, which raises LaunchError
        try:
            os.write(status_fd, f"{type(exc).__name__}: {exc}".encode("utf-8", "replace")[:2000])
        finally:
            os._exit(70)


def launcher(uid: int, gid: int, status_fd: int, argv: list[str]) -> list[str]:
    """The command line that runs argv as uid/gid under the filter (``sys.executable`` first)."""
    if not SOURCE:
        raise LaunchError("the launcher source was not read at import")
    return [sys.executable, "-I", "-S", "-c", SOURCE + "\n\n_launch(sys.argv[1:])\n",
            str(status_fd), str(uid), str(gid), *argv]


# -- the parent (verify.py, root) ---------------------------------------------------------------

def processes() -> list[tuple[int, set[int], str]]:
    """(pid, the real/effective/saved/file-system uids of its live threads, its name) of every
    thread group with a live thread. A group whose leader has exited while another thread runs on
    shows its leader as a zombie; gVisor cannot list the task directory of such a group, so there
    the group's own status, a zombie that still counts more than one thread, stands for it."""
    found = []
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            tids = os.listdir(f"/proc/{entry}/task")
        except OSError:
            try:
                with open(f"/proc/{entry}/status", encoding="ascii", errors="replace") as handle:
                    fields = dict(line.split(":", 1) for line in handle if ":" in line)
            except OSError:
                continue
            state = fields.get("State", "").split()
            threads = fields.get("Threads", "").strip()
            if state and state[0] in ("Z", "X") and (int(threads) if threads.isdigit() else 1) < 2:
                continue
            uids = {int(u) for u in fields.get("Uid", "").split()[:4]}
            if uids:
                found.append((int(entry), uids, fields.get("Name", "").strip()))
            continue
        uids, name = set(), ""
        for tid in tids:
            try:
                with open(f"/proc/{entry}/task/{tid}/status", encoding="ascii", errors="replace") as handle:
                    fields = dict(line.split(":", 1) for line in handle if ":" in line)
            except OSError:
                continue
            state = fields.get("State", "").split()
            if state and state[0] in ("Z", "X"):
                continue
            uids.update(int(u) for u in fields.get("Uid", "").split()[:4])
            name = name or fields.get("Name", "").strip()
        if uids:
            found.append((int(entry), uids, name))
    return found


def _kill_non_root(timeout_s: float) -> list[str]:
    """SIGKILL every process that is not root's until none has appeared for QUIET_S seconds;
    returns 'uid:name' of each one killed."""
    killed, quiet_since, deadline = {}, None, time.monotonic() + timeout_s
    while True:
        now = time.monotonic()
        alive = [p for p in processes() if p[1] != {0}]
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
    """Stop the desktop and every process that is not root's (see the module docstring); returns
    'uid:name' of what was killed."""
    supervisors = [pid for pid, uids, name in processes() if uids == {0} and name.startswith("supervisord")]
    programs = os.path.lexists(SUPERVISOR_PROGRAMS) and stat.S_ISDIR(os.lstat(SUPERVISOR_PROGRAMS).st_mode)
    confs = sorted(SUPERVISOR_PROGRAMS.glob("*.conf")) if programs else []
    if supervisors and confs:
        aside = Path(tempfile.mkdtemp(prefix="supervisor-programs-", dir=SUPERVISOR_PROGRAMS.parent))
        for conf in confs:
            os.rename(conf, aside / conf.name)
        for pid in supervisors:
            os.kill(pid, signal.SIGHUP)
    return _kill_non_root(timeout_s)


def sweep(after: str) -> list[str]:
    """After a run whose account's processes are all dead: kill every process that is not root's
    and record it in FOUND (it can only come from the run)."""
    found = [f"{entry} (after {after})" for entry in _kill_non_root(60.0)]
    FOUND.extend(found)
    return found
