"""Fresh interpreter for one replay; no scoring imports or expectation data."""

import contextlib
import ctypes
import errno
import json
import os
import resource
import runpy
import sys


def restrict(root):
    seccomp = ctypes.CDLL('libseccomp.so.2')
    seccomp.seccomp_init.restype = ctypes.c_void_p
    policy = ctypes.c_void_p(seccomp.seccomp_init(0x7fff0000))
    if not policy:
        raise RuntimeError('cannot initialize replay policy')
    for name in (b'socket', b'socketpair', b'io_uring_setup', b'ptrace', b'clone', b'clone3',
                 b'fork', b'vfork', b'execve', b'execveat', b'unshare', b'setns'):
        number = seccomp.seccomp_syscall_resolve_name(name)
        if number < 0 or seccomp.seccomp_rule_add(policy, 0x50000 | errno.EPERM, number, 0):
            raise RuntimeError('cannot restrict replay syscalls')
    if ctypes.CDLL(None).prctl(38, 1, 0, 0, 0):
        raise RuntimeError('cannot set no_new_privs')
    os.chroot(root)
    os.chdir('/')
    os.setgroups([])
    os.setresgid(60001, 60001, 60001)
    os.setresuid(60001, 60001, 60001)
    if 0 in os.getresuid() or 0 in os.getresgid() or seccomp.seccomp_load(policy):
        raise RuntimeError('unsafe replay credentials or policy')
    seccomp.seccomp_release(policy)
    for limit, value in ((resource.RLIMIT_AS, 1024**3), (resource.RLIMIT_CORE, 0),
                         (resource.RLIMIT_CPU, 60), (resource.RLIMIT_FSIZE, 20000000)):
        resource.setrlimit(limit, (value, value))


def main():
    import numpy

    if numpy.__version__ != '2.4.4':
        raise RuntimeError('incorrect replay runtime')
    root, descriptor = sys.argv[1:]
    restrict(root)
    sys.argv = ['/gillespie_solver.py']
    os.write(1, b'I')
    with contextlib.redirect_stdout(sys.stderr):
        replay = runpy.run_path(sys.argv[0])['replay']
        os.write(1, b'R')
        result = replay(json.load(sys.stdin))
        with os.fdopen(int(descriptor), 'w', encoding='utf-8') as output:
            output.write(json.dumps(result, separators=(',', ':'), allow_nan=False))


if __name__ == '__main__':
    main()
