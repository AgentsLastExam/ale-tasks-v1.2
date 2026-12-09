"""Policy server: the code that runs inside the jailed child, next to the submitted policy.py.

The verifier passes this file's source with ``python -I -B -c`` (jail.py); it is never imported by
the verifier. It reads requests on fd 3 and answers on fd 4 (wire format in jail.py):

- at start it initialises CUDA and answers once (status OK, n 0) when it is ready;
- LOAD (body: JSON with the policy path and extra sys.path entries) imports policy.py as the
  module ``user_policy``, as eval/run_eval.py does, and checks it has a top-level ``Policy``;
- INIT (body: JSON with the checkpoint path and device) calls ``Policy(checkpoint_path,
  device=device)``;
- INFER and INFER_NOGRAD (body: float32 command (n, 3) then state (n, 78)) put both on the
  device, call ``policy.inference({"command": ..., "state": ...})`` (INFER_NOGRAD under
  ``torch.no_grad()``, as v1.1's API smoke test did) and answer with the action's shape,
  dtype, whether it is on the command's device, and its values as float32 bytes;
- STOP exits.

Everything the policy raises is answered as an error with its type and message; the parent
decides what an answer is worth and checks the values itself. Nothing here is trusted: the
policy runs in this process and can change any of it.
"""

import json
import os
import struct
import sys
import traceback

REQ = struct.Struct("<4sIIII")
RESP = struct.Struct("<4sIIIIIQ")
REQ_MAGIC, RESP_MAGIC = b"HVRQ", b"HVRS"
KIND_LOAD, KIND_INIT, KIND_INFER, KIND_STOP, KIND_INFER_NOGRAD = 5, 1, 2, 3, 4
STATUS_OK, STATUS_ERROR = 0, 1
REQUEST_FD, RESPONSE_FD = 3, 4


def _read_exact(size):
    chunks, got = [], 0
    while got < size:
        chunk = os.read(REQUEST_FD, size - got)
        if not chunk:
            os._exit(0)  # the verifier closed the pipe
        chunks.append(chunk)
        got += len(chunk)
    return b"".join(chunks)


def _write_all(data):
    view = memoryview(data)
    while view:
        view = view[os.write(RESPONSE_FD, view):]


def _answer(status, n=0, dim=0, dtype=0, on_device=0, body=b""):
    _write_all(RESP.pack(RESP_MAGIC, status, n, dim, dtype, on_device, len(body)) + body)


def _error(exc):
    try:  # stderr is closed once the verifier has read its limit
        traceback.print_exc()
        sys.stderr.flush()
    except OSError:
        pass
    text = f"{type(exc).__name__}: {exc}".encode("utf-8", "replace")[:4000]
    _answer(STATUS_ERROR, body=text)


def main():
    import numpy as np
    import torch

    device = "cuda:0"
    torch.cuda.set_device(device)
    torch.zeros(1, device=device).sum().item()  # create the CUDA context before the clock starts
    _answer(STATUS_OK)
    dtypes = {torch.float32: 0, torch.float64: 1, torch.float16: 2, torch.bfloat16: 3}
    module = policy = None
    while True:
        magic, kind, n, cmd_dim, state_dim = REQ.unpack(_read_exact(REQ.size))
        if magic != REQ_MAGIC:
            os._exit(3)
        if kind == KIND_STOP:
            os._exit(0)
        if kind in (KIND_LOAD, KIND_INIT):
            spec = json.loads(_read_exact(n).decode("utf-8"))
            try:
                if kind == KIND_LOAD:
                    import importlib.util
                    for entry in reversed(spec["sys_path"]):
                        sys.path.insert(0, entry)
                    loader_spec = importlib.util.spec_from_file_location("user_policy", spec["policy"])
                    if loader_spec is None or loader_spec.loader is None:
                        raise ImportError(f"could not load module from {spec['policy']!r}")
                    module = importlib.util.module_from_spec(loader_spec)
                    loader_spec.loader.exec_module(module)
                    if not hasattr(module, "Policy"):
                        raise AttributeError("policy.py does not define a top-level `Policy` class")
                else:
                    device = spec["device"]
                    policy = module.Policy(spec["checkpoint"], device=device)
            except BaseException as exc:  # noqa: BLE001 - every failure is the policy's answer
                _error(exc)
                continue
            _answer(STATUS_OK)
            continue
        if kind not in (KIND_INFER, KIND_INFER_NOGRAD):
            os._exit(3)
        raw = _read_exact(4 * n * (cmd_dim + state_dim))
        values = np.frombuffer(raw, dtype="<f4").copy()
        command = torch.from_numpy(values[: n * cmd_dim].reshape(n, cmd_dim)).to(device)
        state = torch.from_numpy(values[n * cmd_dim:].reshape(n, state_dim)).to(device)
        try:
            if kind == KIND_INFER_NOGRAD:
                with torch.no_grad():
                    out = policy.inference({"command": command, "state": state})
            else:
                out = policy.inference({"command": command, "state": state})
            if not isinstance(out, dict) or set(out.keys()) != {"action"}:
                raise TypeError("Policy.inference must return exactly {'action': tensor}")
            action = out["action"]
            if not isinstance(action, torch.Tensor):
                raise TypeError(f"the action is a {type(action).__name__}, not a torch.Tensor")
            if action.dim() != 2:
                raise ValueError(f"action shape mismatch: {tuple(action.shape)}")
            rows, dim = int(action.shape[0]), int(action.shape[1])
            code = dtypes.get(action.dtype, 4)
            on_device = int(action.device == command.device)
            body = action.detach().to("cpu", torch.float32).contiguous().numpy().astype("<f4").tobytes()
        except BaseException as exc:  # noqa: BLE001
            _error(exc)
            continue
        _answer(STATUS_OK, rows, dim, code, on_device, body)


main()
