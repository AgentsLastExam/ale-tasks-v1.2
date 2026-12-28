"""Block network access in the analysis child before importing any submitted code."""
import ctypes
import errno
import os
import sys


def restrict():
    lib = ctypes.CDLL("libseccomp.so.2")
    lib.seccomp_init.restype = ctypes.c_void_p
    ctx = ctypes.c_void_p(lib.seccomp_init(0x7FFF0000))  # SCMP_ACT_ALLOW
    if not ctx:
        raise RuntimeError("could not create syscall filter")
    try:
        for name in (b"socket", b"connect", b"io_uring_setup"):
            number = lib.seccomp_syscall_resolve_name(name)
            deny = 0x00050000 | errno.EPERM  # SCMP_ACT_ERRNO
            if number < 0 or lib.seccomp_rule_add(ctx, deny, number, 0):
                raise RuntimeError("could not restrict network access")
        if lib.seccomp_load(ctx):
            raise RuntimeError("could not enable syscall filter")
    finally:
        lib.seccomp_release(ctx)


if __name__ == "__main__":
    try:
        restrict()
        os.execv(sys.executable, [sys.executable, "-I", *sys.argv[1:]])
    except Exception:
        sys.exit(126)
