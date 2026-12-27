"""The verifier's side of the jailed policy: a Policy-shaped proxy whose calls go to the child.

``RemotePolicy.inference`` has the signature eval/run_eval.py expects, so the verifier's copy of
the rollout code calls it as it would call a submitted Policy. Each call sends the command and
state as float32 bytes and checks the answer here, in the parent, before the simulator sees it:
exactly one ``action`` of shape (N, 23), dtype float32, on the command's device (the child
reports these three), finite, and ``|action| <= 100`` (SUCCESS.md section 2) at every step.
Any other answer, an exception the policy raised, a child that died or a call that ran past its
limit is a ``PolicyFailure``: the submission's fault, scored 0. Limits (stated in SUCCESS.md):

- import of policy.py: IMPORT_LIMIT_S; ``Policy.__init__``: INIT_LIMIT_S (v1.1's gate);
- one ``inference`` call: CALL_LIMIT_S; all calls of one sweep together: SWEEP_POLICY_LIMIT_S,
  SUCCESS.md section 7's 30 minutes. Time spent by the simulator is never counted here.
"""

from __future__ import annotations

import json
import os
import struct
import time

import numpy as np
import torch

import jail

ACTION_DIM = 23
STATE_DIM = 78
COMMAND_DIM = 3
MAX_ABS_ACTION = 100.0
START_LIMIT_S = 300.0
IMPORT_LIMIT_S = 300.0
INIT_LIMIT_S = 60.0
CALL_LIMIT_S = 300.0
SWEEP_POLICY_LIMIT_S = 1800.0

REQ = struct.Struct("<4sIIII")
RESP = struct.Struct("<4sIIIIIQ")
REQ_MAGIC, RESP_MAGIC = b"HVRQ", b"HVRS"
KIND_LOAD, KIND_INIT, KIND_INFER, KIND_STOP, KIND_INFER_NOGRAD = 5, 1, 2, 3, 4
STATUS_OK, STATUS_ERROR = 0, 1
DTYPES = {0: "torch.float32", 1: "torch.float64", 2: "torch.float16", 3: "torch.bfloat16", 4: "another dtype"}
MAX_BODY = 1 << 26
MAX_ERROR = 4000


class PolicyFailure(Exception):
    """The submitted policy failed a check: reward 0 with this reason."""


class RemotePolicy:
    def __init__(self, child: jail.Child, device: str):
        self.child = child
        self.device = torch.device(device)
        self.calls = 0
        self.policy_seconds = 0.0
        self.max_call_seconds = 0.0
        self.max_abs_action = 0.0
        self.timings: dict[str, float] = {}
        self.progress_path: str | None = None  # where the verifier reads the calls' time so far

    # -- requests ---------------------------------------------------------------------------

    def _ask(self, kind: int, n: int, a: int, b: int, body: bytes, limit: float, what: str):
        started = time.monotonic()
        deadline = started + limit
        try:
            self.child.send(REQ.pack(REQ_MAGIC, kind, n, a, b) + body, deadline)
            header = self.child.receive(RESP.size, deadline)
            magic, status, rows, dim, dtype, on_device, length = RESP.unpack(header)
            if magic != RESP_MAGIC or length > MAX_BODY:
                raise PolicyFailure(f"{what}: the policy process wrote something other than an answer")
            payload = self.child.receive(length, deadline) if length else b""
        except jail.ChildGone as exc:
            elapsed = time.monotonic() - started
            if elapsed >= limit:
                raise PolicyFailure(f"{what} took longer than {limit:.0f} s") from None
            raise PolicyFailure(f"{what}: {exc}") from None
        elapsed = time.monotonic() - started
        if status == STATUS_ERROR:
            message = payload[:MAX_ERROR].decode("utf-8", "replace")
            raise PolicyFailure(f"{what} raised {message}")
        if status != STATUS_OK:
            raise PolicyFailure(f"{what}: the policy process wrote something other than an answer")
        return rows, dim, dtype, on_device, payload, elapsed

    def start(self) -> None:
        """Wait for the server's ready answer (interpreter, torch and CUDA up)."""
        started = time.monotonic()
        try:
            header = self.child.receive(RESP.size, started + START_LIMIT_S)
        except jail.ChildGone as exc:
            raise PolicyFailure(f"the policy process did not start: {exc}") from None
        magic, status, *_rest, length = RESP.unpack(header)
        if magic != RESP_MAGIC or status != STATUS_OK or length:
            raise PolicyFailure("the policy process wrote something other than its ready answer")
        self.timings["start_s"] = round(time.monotonic() - started, 3)

    def load(self, policy_path: str, checkpoint_path: str, sys_path: list[str]) -> None:
        spec = json.dumps({"policy": policy_path, "sys_path": sys_path}).encode()
        *_unused, elapsed = self._ask(KIND_LOAD, len(spec), 0, 0, spec, IMPORT_LIMIT_S, "importing policy.py")
        self.timings["import_s"] = round(elapsed, 3)
        spec = json.dumps({"checkpoint": checkpoint_path, "device": str(self.device)}).encode()
        *_unused, elapsed = self._ask(KIND_INIT, len(spec), 0, 0, spec, INIT_LIMIT_S, "Policy.__init__")
        self.timings["init_s"] = round(elapsed, 3)

    def stop(self) -> None:
        try:
            self.child.send(REQ.pack(REQ_MAGIC, KIND_STOP, 0, 0, 0), time.monotonic() + 5)
        except (jail.ChildGone, OSError):
            pass

    # -- the Policy API ---------------------------------------------------------------------

    def inference(self, obs: dict[str, torch.Tensor], *, no_grad: bool = False) -> dict[str, torch.Tensor]:
        command = obs["command"].detach().to("cpu", torch.float32).contiguous()
        state = obs["state"].detach().to("cpu", torch.float32).contiguous()
        n = int(command.shape[0])
        assert tuple(command.shape) == (n, COMMAND_DIM) and tuple(state.shape) == (n, STATE_DIM)
        body = command.numpy().astype("<f4").tobytes() + state.numpy().astype("<f4").tobytes()
        if self.policy_seconds >= SWEEP_POLICY_LIMIT_S:
            raise PolicyFailure(f"the policy's inference calls took more than {SWEEP_POLICY_LIMIT_S:.0f} s in one sweep")
        budget = SWEEP_POLICY_LIMIT_S - self.policy_seconds
        limit = min(CALL_LIMIT_S, budget)
        kind = KIND_INFER_NOGRAD if no_grad else KIND_INFER
        started = time.monotonic()
        try:
            rows, dim, dtype, on_device, payload, elapsed = self._ask(
                kind, n, COMMAND_DIM, STATE_DIM, body, limit, f"Policy.inference (call {self.calls + 1}, N={n})")
        except PolicyFailure:
            if budget < CALL_LIMIT_S and time.monotonic() - started >= budget:
                raise PolicyFailure(f"the policy's inference calls took more than {SWEEP_POLICY_LIMIT_S:.0f} s "
                                    f"in one sweep (call {self.calls + 1})") from None
            raise
        self.calls += 1
        self.policy_seconds += elapsed
        self.max_call_seconds = max(self.max_call_seconds, elapsed)
        if self.progress_path and self.calls % 200 == 0:
            self.write_progress()
        if (rows, dim) != (n, ACTION_DIM):
            raise PolicyFailure(f"action shape mismatch: {(rows, dim)} for N={n}, expected {(n, ACTION_DIM)}")
        if dtype != 0:
            raise PolicyFailure(f"action dtype mismatch: {DTYPES.get(dtype, 'another dtype')}, expected torch.float32")
        if not on_device:
            raise PolicyFailure("action device mismatch: the action is not on the device of obs['command']")
        if len(payload) != 4 * n * ACTION_DIM:
            raise PolicyFailure("the policy process wrote something other than an answer")
        values = np.frombuffer(payload, dtype="<f4").reshape(n, ACTION_DIM).copy()
        if not np.isfinite(values).all():
            raise PolicyFailure(f"action contains NaN or Inf (call {self.calls}, N={n})")
        biggest = float(np.abs(values).max()) if values.size else 0.0
        if biggest > MAX_ABS_ACTION:
            raise PolicyFailure(f"action magnitude {biggest:.4f} exceeds {MAX_ABS_ACTION} (call {self.calls}, N={n})")
        self.max_abs_action = max(self.max_abs_action, biggest)
        return {"action": torch.from_numpy(values).to(self.device)}

    def write_progress(self) -> None:
        tmp = self.progress_path + ".tmp"
        with open(tmp, "w") as handle:
            json.dump({"calls": self.calls, "policy_seconds": round(self.policy_seconds, 3)}, handle)
        os.replace(tmp, self.progress_path)

    def report(self) -> dict[str, float | int]:
        return {
            **self.timings,
            "inference_calls": self.calls,
            "inference_seconds": round(self.policy_seconds, 3),
            "max_call_seconds": round(self.max_call_seconds, 4),
            "max_abs_action": round(self.max_abs_action, 6),
        }
