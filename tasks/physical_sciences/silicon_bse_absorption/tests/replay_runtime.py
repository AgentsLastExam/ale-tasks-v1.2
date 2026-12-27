"""Bounded, stage-local execution of verifier-owned scientific programs."""

import contextlib
from contextvars import ContextVar
import os
import signal
import subprocess
import time


STAGE_SECONDS = {"band": 6 * 60, "sigma": 12 * 60, "optical": 10 * 60}
VERIFIER_RANKS = 4
ACTIVE_DEADLINE = ContextVar("silicon_replay_deadline", default=None)


class ReplayLimit(Exception):
    """The submission exhausted a published reproduction budget."""


class VerifierFault(Exception):
    """A comparison was not completed; this is not evidence of incorrect work."""


class VerificationIncomplete(VerifierFault):
    def __init__(self, report):
        super().__init__("Scientific verification incomplete; no reward assigned")
        self.report = report


class InputRejected(RuntimeError):
    """An explicit scientific-program input rejection, not an infrastructure failure."""


def time_left():
    active = ACTIVE_DEADLINE.get()
    if active is None:
        return float(max(STAGE_SECONDS.values()))
    return max(0.0, active[1] - time.monotonic())


def timeout_problem(exc):
    command = exc.cmd if isinstance(exc.cmd, (list, tuple)) else [exc.cmd]
    program = next((str(part).rsplit("/", 1)[-1] for part in command if str(part).endswith(".x")),
                   str(command[0]))
    active = ACTIVE_DEADLINE.get()
    stage = active[0] if active else "replay"
    return f"{stage}: verifier {program} exceeded its {exc.timeout:g} s execution allowance; no comparison completed"


class ReplayBudget:
    def __init__(self, report, limits=None):
        self.remaining = dict(STAGE_SECONDS if limits is None else limits)
        self.transfer = limits is None
        self.report = report.setdefault("replay_budget", {})

    @contextlib.contextmanager
    def stage(self, name):
        started = time.monotonic()
        if self.transfer and name == "optical":
            self.remaining[name] += self.remaining["sigma"]
            self.remaining["sigma"] = 0.0
        remaining = self.remaining[name]
        record = self.report.setdefault(name, {"limit_seconds": remaining, "seconds": 0.0})
        token = ACTIVE_DEADLINE.set((name, started + remaining))
        try:
            if remaining <= 0:
                raise ReplayLimit(f"{name} reproduction budget exhausted")
            yield
            if time.monotonic() - started >= remaining:
                raise ReplayLimit(f"{name} reproduction budget exhausted")
        except ReplayLimit:
            record["exhausted"] = True
            raise
        except subprocess.TimeoutExpired as exc:
            raise VerifierFault(timeout_problem(exc)) from exc
        finally:
            elapsed = time.monotonic() - started
            self.remaining[name] = max(0.0, remaining - elapsed)
            record["seconds"] = round(record["seconds"] + elapsed, 3)
            record["remaining_seconds"] = round(self.remaining[name], 3)
            ACTIVE_DEADLINE.reset(token)


def execute(argv, work, output, env, timeout):
    remaining = time_left()
    allowance = min(timeout, remaining)
    if allowance <= 0:
        if ACTIVE_DEADLINE.get() is not None and remaining <= 0:
            raise ReplayLimit("reproduction budget exhausted before launch")
        raise VerifierFault("replay stage budget exhausted; no process launched")
    try:
        process = subprocess.Popen(argv, cwd=work, env=env, stdout=output, stderr=subprocess.STDOUT,
                                   stdin=subprocess.DEVNULL, start_new_session=True)
    except OSError as exc:
        raise VerifierFault(f"could not launch verifier program {argv[0]}: {exc}") from exc
    try:
        return process.wait(timeout=allowance)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()
        active = ACTIVE_DEADLINE.get()
        if active is not None and time_left() <= 0:
            raise ReplayLimit(f"{active[0]} reproduction budget exhausted in {argv[-1]}") from None
        raise


def tool_failure(name, returncode, text):
    message = f"verifier {name} exited {returncode}:\n{text[-1500:]}"
    lowered = text.lower()
    resource_failure = returncode < 0 or returncode in (137, 143) or any(
        word in lowered for word in ("out of memory", "cannot allocate memory", "bad_alloc", "no space left"))
    if not resource_failure and "degener" in lowered and ("error" in lowered or "override" in lowered):
        raise InputRejected(message)
    raise VerifierFault(message)
