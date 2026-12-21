"""Run the submitted controller.py in a process of its own and call it over a pipe.

The verifier (verify.py) runs the plant, the driver's policy loop and every metric itself. It
starts one controller process per pass. State persists within a pass; neither scored policy
receives the other policy's history or the held-out prediction observations.

The controller process:

- is ``python -I`` running this file as the account ``controller``, in a new empty directory
  (also its ``$HOME`` and ``$TMPDIR``) that holds a copy of controller.py and is deleted
  afterwards; the verifier's stage directory, which holds the hidden trace, is root-only, so
  the account cannot read it;
- is made non-dumpable before the controller is loaded, so its ``/proc`` entries belong to
  root, and runs under a seccomp filter that refuses sockets of every kind (no network),
  System V IPC, POSIX message queues, io_uring, ptrace, process_vm_readv/writev, leaving its
  process group and becoming dumpable again; everything it starts is killed at the end;
- has its address space capped (RLIMIT_AS), each file it writes (RLIMIT_FSIZE) and its account's
  processes and threads (RLIMIT_NPROC) limited, and core dumps off;
- can write only to its own directory (the verifier makes the shared writable directories
  /tmp, /var/tmp, /run/lock, /dev/shm and /dev/mqueue root-only for the replay); a watchdog
  thread here kills it when that directory holds more than a set size or number of entries;
- receives only the driver's arguments, as JSON: the training rows, one observation, one
  forecast, the mode; replies carry floats, bounded line numbers on sampled action calls,
  or short error text. Nothing it prints is
  read. The model fit_model returns stays in the controller process and is passed back to its
  functions as the same object, as the driver does.

This file must stay importable without the verifier's other modules: the controller process
imports nothing else from the stage directory, which it cannot read.
"""

from __future__ import annotations

import json
import os
import select
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

_LENGTH = struct.Struct("<I")
_VALUE = struct.Struct("<d")
_MAX_TEXT = 2000
_MAX_LINES = 2048
_THREAD_VARIABLES = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
                     "NUMEXPR_NUM_THREADS", "NUMEXPR_MAX_THREADS", "LOKY_MAX_CPU_COUNT")


class ControllerFailure(Exception):
    """The controller failed: it raised, timed out, crashed or broke the protocol."""


class RunnerError(RuntimeError):
    """The runner itself failed, not the controller, so no score can be given."""


class StartupTimeout(RunnerError):
    """The process did not finish setup before its deadline."""


class _Timeout(Exception):
    pass


class _Closed(Exception):
    pass


class RemoteController:
    """The driver's view of a controller module, backed by the controller process.

    ``fit_model`` returns ``None``: the real model lives in the controller process, which
    passes it to its own ``predict_next_temperature`` and ``select_action``.
    """

    def __init__(self, controller_source: bytes, *, runner: Path, user: str, threads: int,
                 memory_limit_bytes: int, time_limit_s: float, workdir_root: Path,
                 process_limit: int, file_size_limit_bytes: int, disk_limit_bytes: int,
                 entry_limit: int) -> None:
        self.source = controller_source
        self.runner = runner
        self.user = user
        self.threads = threads
        self.memory_limit_bytes = memory_limit_bytes
        self.time_limit_s = time_limit_s
        self.workdir_root = workdir_root
        self.process_limit = process_limit
        self.file_size_limit_bytes = file_size_limit_bytes
        self.disk_limit_bytes = disk_limit_bytes
        self.entry_limit = entry_limit
        self.disk_peak_bytes = 0
        self._disk_problem: str | None = None
        self._stop = threading.Event()
        self._watchdog: threading.Thread | None = None
        self.calls = 0
        self.samples = []
        self.started = 0.0
        self.deadline = 0.0
        self._proc: subprocess.Popen | None = None
        self._home: Path | None = None
        self._to_child: int | None = None
        self._from_child: int | None = None

    # -- the controller module's three functions ---------------------------------------------

    def fit_model(self, training_rows: list[dict]) -> None:
        tag, _ = self._call({"op": "fit", "rows": training_rows})
        if tag != b"F":
            raise ControllerFailure("protocol violation after fit_model")
        return None

    def predict_next_temperature(self, model, observation: dict) -> float:
        value = self._value({"op": "predict", "obs": observation}, "predict_next_temperature")
        if value != value or value in (float("inf"), float("-inf")):
            raise ControllerFailure("predict_next_temperature returned a non-finite value")
        return value

    def select_action(self, mode: str, observation: dict, forecast: list[dict], model) -> float:
        request = {"op": "act", "mode": mode, "obs": observation, "forecast": forecast}
        day, quarter = divmod(observation['step'], 96)
        if 25 <= day <= 27 and (quarter == 0 or quarter - (day - 25) in (32, 48, 64, 68, 76, 80)):
            tag, payload = self._call(dict(request, op="sample"))
            if tag != b"A":
                raise ControllerFailure("protocol violation after sampled select_action")
            value, lines = payload
            self.samples.append({'observation': observation, 'flow_kg_s': value, 'lines': lines,
                                 'lookahead': [forecast[index] for index in (1, 4, 12, 23)]})
        else:
            value = self._value(request, "select_action")
        if not any(abs(value - flow) <= 1e-8 for flow in (0.0, 0.1, 0.3)):
            raise ControllerFailure(f"select_action returned {value!r} at step {observation['step']} "
                                    f"in {mode}; actions must be 0.0, 0.1 or 0.3 kg/s")
        return value

    # -- lifecycle ---------------------------------------------------------------------------

    def start(self) -> None:
        """Start the process, lock it down and load controller.py."""
        import pwd

        account = pwd.getpwnam(self.user)
        self._home = Path(tempfile.mkdtemp(prefix="controller-", dir=self.workdir_root))
        controller_path = self._home / "controller.py"
        controller_path.write_bytes(self.source)
        controller_path.chmod(0o644)
        os.chown(self._home, account.pw_uid, account.pw_gid)
        self._home.chmod(0o700)
        env = {
            "PATH": os.pathsep.join([os.path.dirname(sys.executable), "/usr/local/bin", "/usr/bin", "/bin"]),
            "HOME": str(self._home),
            "TMPDIR": str(self._home),
            "LANG": "C.UTF-8",
            "MPLBACKEND": "Agg",
            **{name: str(self.threads) for name in _THREAD_VARIABLES},
        }
        to_child_read, to_child_write = os.pipe()
        from_child_read, from_child_write = os.pipe()
        self.started = time.monotonic()
        self.deadline = self.started + self.time_limit_s
        try:
            self._proc = subprocess.Popen(
                [sys.executable, "-I", str(self.runner), str(to_child_read), str(from_child_write),
                 str(controller_path), str(self.memory_limit_bytes), str(self.process_limit),
                 str(self.file_size_limit_bytes)],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                close_fds=True, pass_fds=(to_child_read, from_child_write), cwd=str(self._home),
                env=env, start_new_session=True, user=account.pw_uid, group=account.pw_gid,
                extra_groups=[], umask=0o077,
            )
        finally:
            os.close(to_child_read)
            os.close(from_child_write)
        self._to_child, self._from_child = to_child_write, from_child_read
        os.set_blocking(self._to_child, False)
        self._watchdog = threading.Thread(target=self._watch_disk, daemon=True)
        self._watchdog.start()
        try:
            tag, text = self._receive()
        except _Timeout:
            raise StartupTimeout("controller process did not start within the time limit") from None
        except _Closed:
            raise RunnerError(f"controller process failed to start "
                              f"(exit code {self._exit_code()})") from None
        if tag == b"X":
            raise RunnerError(f"controller sandbox could not be set up: {text}")
        if tag != b"S":
            raise RunnerError(f"unexpected first message from the controller process: {tag!r}")
        try:
            tag, text = self._receive()
        except _Timeout:
            raise ControllerFailure("loading controller.py exceeded the time limit") from None
        except _Closed:
            self._raise_disk_problem()
            raise ControllerFailure(f"controller process exited while loading controller.py "
                                    f"(code {self._exit_code()})") from None
        if tag == b"E":
            raise ControllerFailure(f"loading controller.py failed: {text}")
        if tag != b"L":
            raise ControllerFailure("protocol violation while loading controller.py")

    def elapsed(self) -> float:
        return time.monotonic() - self.started if self.started else 0.0

    def memory_peak_mib(self) -> dict:
        """The controller process's peak address space and resident set so far (diagnostic)."""
        peaks = {}
        if self._proc is not None:
            try:
                for line in Path(f"/proc/{self._proc.pid}/status").read_text().splitlines():
                    key, _, value = line.partition(":")
                    if key in ("VmPeak", "VmHWM"):
                        peaks[key] = round(int(value.split()[0]) / 1024, 1)
            except (OSError, ValueError, IndexError):
                pass
        return peaks

    def close(self) -> None:
        """Kill the controller and everything it started, and delete its directory."""
        self._stop.set()
        if self._watchdog is not None:
            self._watchdog.join()
            self._watchdog = None
        if self._proc is not None:
            try:
                os.killpg(self._proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
            self._proc.wait()
            self._proc = None
        for fd in (self._to_child, self._from_child):
            if fd is not None:
                os.close(fd)
        self._to_child = self._from_child = None
        if self._home is not None:
            shutil.rmtree(self._home, ignore_errors=True)
            self._home = None

    # -- disk watchdog -----------------------------------------------------------------------

    def _usage(self) -> tuple[int, int]:
        """Bytes allocated and entries under the controller's directory, links not followed."""
        total, entries, stack = 0, 0, [str(self._home)]
        while stack and entries <= self.entry_limit:
            try:
                with os.scandir(stack.pop()) as scan:
                    for entry in scan:
                        entries += 1
                        try:
                            info = entry.stat(follow_symlinks=False)
                        except OSError:
                            continue
                        total += info.st_blocks * 512
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(entry.path)
            except OSError:
                continue
        return total, entries

    def _watch_disk(self) -> None:
        while not self._stop.wait(0.5):
            used, entries = self._usage()
            self.disk_peak_bytes = max(self.disk_peak_bytes, used)
            if used > self.disk_limit_bytes or entries > self.entry_limit:
                self._disk_problem = (
                    f"the controller's directory grew past the replay's limit of "
                    f"{self.disk_limit_bytes >> 20} MiB or {self.entry_limit} entries "
                    f"({used >> 20} MiB, {entries} entries); it was stopped")
                try:
                    os.killpg(self._proc.pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    pass
                return

    def _raise_disk_problem(self) -> None:
        if self._watchdog is not None:
            self._watchdog.join(timeout=2)
        if self._disk_problem is not None:
            raise ControllerFailure(self._disk_problem) from None

    # -- protocol ----------------------------------------------------------------------------

    def _value(self, request: dict, name: str) -> float:
        tag, value = self._call(request)
        if tag != b"V":
            raise ControllerFailure(f"protocol violation after {name}")
        return value

    def _call(self, request: dict):
        self.calls += 1
        data = json.dumps(request, allow_nan=False).encode("utf-8")
        try:
            self._write(_LENGTH.pack(len(data)) + data)
            tag, payload = self._receive()
        except _Timeout:
            raise ControllerFailure(f"the replay exceeded its {self.time_limit_s:.0f} s time limit "
                                    f"(call {self.calls}, {request['op']})") from None
        except (_Closed, BrokenPipeError):
            self._raise_disk_problem()
            raise ControllerFailure(f"controller process exited during {request['op']} "
                                    f"(code {self._exit_code()})") from None
        if tag == b"E":
            raise ControllerFailure(f"{request['op']} raised {payload}")
        return tag, payload

    def _exit_code(self):
        try:
            return self._proc.wait(timeout=1)
        except subprocess.TimeoutExpired:
            return None

    def _remaining(self) -> float:
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise _Timeout
        return remaining

    def _write(self, data: bytes) -> None:
        view = memoryview(data)
        poller = select.poll()
        poller.register(self._to_child, select.POLLOUT)
        while view:
            if not poller.poll(self._remaining() * 1000):
                raise _Timeout
            try:
                view = view[os.write(self._to_child, view):]
            except BlockingIOError:
                continue

    def _read(self, size: int) -> bytes:
        buffer = bytearray()
        poller = select.poll()
        poller.register(self._from_child, select.POLLIN)
        while len(buffer) < size:
            if not poller.poll(self._remaining() * 1000):
                raise _Timeout
            chunk = os.read(self._from_child, size - len(buffer))
            if not chunk:
                raise _Closed
            buffer += chunk
        return bytes(buffer)

    def _receive(self):
        tag = self._read(1)
        if tag == b"V":
            return tag, _VALUE.unpack(self._read(_VALUE.size))[0]
        if tag == b"A":
            value = _VALUE.unpack(self._read(_VALUE.size))[0]
            count = _LENGTH.unpack(self._read(_LENGTH.size))[0]
            if count > _MAX_LINES:
                raise ControllerFailure("invalid sampled action length")
            return tag, (value, struct.unpack(f"<{count}I", self._read(count * _LENGTH.size)))
        if tag in (b"S", b"L", b"F"):
            return tag, None
        if tag in (b"X", b"E"):
            (length,) = _LENGTH.unpack(self._read(_LENGTH.size))
            if length > 4 * _MAX_TEXT:
                raise _Closed
            return tag, self._read(length).decode("utf-8", "replace")
        return tag, None


# -- the controller process --------------------------------------------------------------------

def _pack_text(text: str) -> bytes:
    data = text[:_MAX_TEXT].encode("utf-8", "replace")
    return _LENGTH.pack(len(data)) + data


def _describe(exc: BaseException) -> str:
    try:
        return f"{type(exc).__name__}: {exc}"
    except BaseException:
        return type(exc).__name__


# Syscalls the controller process may not make; each fails with EPERM. prctl is allowed, except
# PR_SET_DUMPABLE.
_DENIED_SYSCALLS = {
    "x86_64": (0xC000003E, {
        "socket": 41, "shmget": 29, "semget": 64, "msgget": 68, "mq_open": 240,
        "ptrace": 101, "setpgid": 109, "setsid": 112, "process_vm_readv": 310,
        "process_vm_writev": 311, "io_uring_setup": 425, "io_uring_enter": 426,
        "io_uring_register": 427,
    }),
    "aarch64": (0xC00000B7, {
        "socket": 198, "shmget": 194, "semget": 190, "msgget": 186,
        "mq_open": 180, "ptrace": 117, "setpgid": 154, "setsid": 157, "process_vm_readv": 270,
        "process_vm_writev": 271, "io_uring_setup": 425, "io_uring_enter": 426,
        "io_uring_register": 427,
    }),
}
_PRCTL = {"x86_64": 157, "aarch64": 167}
_PR_GET_DUMPABLE, _PR_SET_DUMPABLE = 3, 4


def _lock_down() -> None:
    """Make this process non-dumpable, then install the seccomp filter, which keeps it so."""
    import ctypes
    import errno
    import platform
    import socket

    machine = platform.machine()
    if machine not in _DENIED_SYSCALLS:
        raise RuntimeError(f"no seccomp filter for {machine}")
    arch, denied = _DENIED_SYSCALLS[machine]
    prctl = _PRCTL[machine]

    class SockFilter(ctypes.Structure):
        _fields_ = [("code", ctypes.c_ushort), ("jt", ctypes.c_ubyte), ("jf", ctypes.c_ubyte), ("k", ctypes.c_uint)]

    class SockFprog(ctypes.Structure):
        _fields_ = [("len", ctypes.c_ushort), ("filter", ctypes.POINTER(SockFilter))]

    load, jeq, jge, ret = 0x20, 0x15, 0x35, 0x06
    allow, deny = 0x7FFF0000, 0x00050000 | errno.EPERM
    numbers = sorted(denied.values())
    code = [(load, 0, 0, 4), (jeq, 1, 0, arch), (ret, 0, 0, 0x80000000), (load, 0, 0, 0)]
    deny_at = len(code) + (1 if machine == "x86_64" else 0) + len(numbers) + 4
    if machine == "x86_64":  # the x32 ABI's syscall numbers
        code.append((jge, deny_at - len(code) - 1, 0, 0x40000000))
    for number in numbers:
        code.append((jeq, deny_at - len(code) - 1, 0, number))
    code.append((jeq, 0, 2, prctl))  # prctl: check its option, else allow
    code.append((load, 0, 0, 16))  # the low 32 bits of the first argument, the option
    code.append((jeq, deny_at - len(code) - 1, 0, _PR_SET_DUMPABLE))
    code.append((ret, 0, 0, allow))
    code.append((ret, 0, 0, deny))
    assert len(code) == deny_at + 1
    filters = (SockFilter * len(code))(*[SockFilter(*row) for row in code])
    program = SockFprog(len(code), filters)
    libc = ctypes.CDLL(None, use_errno=True)
    libc.prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
    if libc.prctl(_PR_SET_DUMPABLE, 0, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), "PR_SET_DUMPABLE failed")
    if libc.prctl(38, 1, 0, 0, 0) != 0:  # PR_SET_NO_NEW_PRIVS
        raise OSError(ctypes.get_errno(), "PR_SET_NO_NEW_PRIVS failed")
    if libc.prctl(22, 2, ctypes.addressof(program), 0, 0) != 0:  # PR_SET_SECCOMP, SECCOMP_MODE_FILTER
        raise OSError(ctypes.get_errno(), "PR_SET_SECCOMP failed")
    if libc.prctl(_PR_SET_DUMPABLE, 1, 0, 0, 0) == 0 or libc.prctl(_PR_GET_DUMPABLE, 0, 0, 0, 0) != 0:
        raise RuntimeError("the process could make itself dumpable again")
    for family in (socket.AF_INET, socket.AF_INET6, socket.AF_UNIX):
        try:
            socket.socket(family, socket.SOCK_STREAM).close()
        except PermissionError:
            continue
        raise RuntimeError("the seccomp filter did not take effect")


def _load_controller(path: Path):
    """The driver's loader: execute controller.py as a module and check its three functions."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("ale_candidate_controller", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load controller module: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for name in ("fit_model", "predict_next_temperature", "select_action"):
        if not callable(getattr(module, name, None)):
            raise ValueError(f"controller.py must define callable {name}()")
    return module


def _sample_action(module, request, model, filename):
    lines = set()

    def trace(frame, event, arg):
        if frame.f_code.co_filename != filename:
            return None
        if event == 'line' and len(lines) < _MAX_LINES:
            lines.add(frame.f_lineno)
        return trace

    previous = sys.gettrace()
    try:
        sys.settrace(trace)
        flow = float(module.select_action(request['mode'], request['obs'], request['forecast'], model))
    finally:
        sys.settrace(previous)
    return b'A' + _VALUE.pack(flow) + _LENGTH.pack(len(lines)) + struct.pack(f'<{len(lines)}I', *sorted(lines))


def _child_main(argv: list[str]) -> None:
    request_fd, reply_fd, controller_path = int(argv[0]), int(argv[1]), Path(argv[2])
    memory_limit, process_limit, file_size_limit = int(argv[3]), int(argv[4]), int(argv[5])

    def send(data: bytes) -> None:
        view = memoryview(data)
        while view:
            view = view[os.write(reply_fd, view):]

    def receive(size: int) -> bytes:
        data = bytearray()
        while len(data) < size:
            chunk = os.read(request_fd, size - len(data))
            if not chunk:
                os._exit(0)
            data += chunk
        return bytes(data)

    try:
        import resource

        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        resource.setrlimit(resource.RLIMIT_AS, (memory_limit, memory_limit))
        resource.setrlimit(resource.RLIMIT_NPROC, (process_limit, process_limit))
        resource.setrlimit(resource.RLIMIT_FSIZE, (file_size_limit, file_size_limit))
        _lock_down()
    except BaseException as exc:
        send(b"X" + _pack_text(_describe(exc)))
        os._exit(70)
    send(b"S")
    try:
        module = _load_controller(controller_path)
    except BaseException as exc:
        send(b"E" + _pack_text(_describe(exc)))
        os._exit(1)
    send(b"L")
    model = None
    while True:
        (length,) = _LENGTH.unpack(receive(_LENGTH.size))
        request = json.loads(receive(length))
        op = request["op"]
        try:
            if op == "fit":
                model = module.fit_model(request["rows"])
                json.dumps(model)
                reply = b"F"
            elif op == "predict":
                reply = b"V" + _VALUE.pack(float(module.predict_next_temperature(model, request["obs"])))
            elif op == "sample":
                reply = _sample_action(module, request, model, str(controller_path))
            else:
                reply = b"V" + _VALUE.pack(float(module.select_action(
                    request["mode"], request["obs"], request["forecast"], model)))
        except BaseException as exc:
            send(b"E" + _pack_text(_describe(exc)))
            os._exit(1)
        del request
        send(reply)


if __name__ == "__main__":
    _child_main(sys.argv[1:])
