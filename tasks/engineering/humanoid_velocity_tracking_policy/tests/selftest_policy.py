"""The verifier's own policy, run in the jail before the submission's (sim_eval.py smoke).

It proves the jail works as intended on this machine, so that a jail that breaks honest policies
fails verification (an error) instead of scoring them 0: inside the child, CUDA works, the account
is not root, no network socket can be created, and neither the verifier's stage directory nor its
result directory can be read or written. It then answers with zeros.
"""

import os
import socket

import torch


class Policy:
    def __init__(self, checkpoint_path: str, device: str):
        problems = []
        if os.getuid() == 0 or os.geteuid() == 0:
            problems.append("runs as root")
        for family in (socket.AF_INET, socket.AF_INET6):
            try:
                socket.socket(family, socket.SOCK_STREAM).close()
                problems.append(f"socket family {family} is allowed")
            except PermissionError:
                pass
        for path in os.environ.get("HV_SELFTEST_UNREADABLE", "").split(":"):
            if path and os.access(path, os.R_OK):
                problems.append(f"{path} is readable")
        for path in os.environ.get("HV_SELFTEST_UNWRITABLE", "").split(":"):
            if path and os.access(path, os.W_OK):
                problems.append(f"{path} is writable")
        self.device = torch.device(device)
        self.weights = torch.load(checkpoint_path, map_location=self.device, weights_only=True)
        if problems:
            raise RuntimeError("; ".join(problems))

    def inference(self, obs):
        command = obs["command"]
        return {"action": torch.zeros((command.shape[0], 23), dtype=torch.float32, device=command.device)
                + 0.0 * self.weights.sum()}
