"""Start one program as the node account, offline: verify.py (root) runs this launcher with
``python -I -S launch.py <status fd> <uid> <gid> <program> [arguments...]`` for every run of the
candidate tool and of the test suite.

Before it executes the program, the launcher drops every group and becomes the account, sets
no_new_privs, so no setuid program gives it more, and installs a seccomp filter, inherited by
everything the program starts, that refuses every socket but AF_UNIX, and io_uring, which can make
sockets. The tool needs no network (the instruction says there is none), but the verifier's
Sandbox has open egress for the Judge; the filter also keeps the account off the desktop's VNC
ports, though verify.py stops the desktop before the account's first process anyway.

Adapted from physical_sciences/hst_acs_wfc_visit_reduction/tests/isolation.py (the same seccomp
filter). A failure is written to the status fd, which the parent reads: it is empty once the
program runs, since the fd is close-on-exec.
"""

import ctypes
import os
import platform
import socket
import sys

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


def seccomp() -> None:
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


def main(argv: list[str]) -> None:
    status_fd, uid, gid, program = int(argv[0]), int(argv[1]), int(argv[2]), argv[3:]
    try:
        os.set_inheritable(status_fd, False)
        os.setgroups([])
        os.setresgid(gid, gid, gid)
        os.setresuid(uid, uid, uid)
        if os.getresuid() != (uid, uid, uid) or os.getresgid() != (gid, gid, gid) or os.getgroups():
            raise RuntimeError("could not drop to the node account")
        seccomp()
        os.execv(program[0], program)
    except BaseException as exc:  # reported to the parent, which raises
        try:
            os.write(status_fd, f"{type(exc).__name__}: {exc}".encode("utf-8", "replace")[:2000])
        finally:
            os._exit(70)


if __name__ == "__main__":
    main(sys.argv[1:])
