"""Store Sabaki saves outside the solver's writable work area."""

import json
import os
import pwd
import socket
import struct
import subprocess
from pathlib import Path

root = Path("/run/ale-go")
root.mkdir(mode=0o755, exist_ok=True)
endpoint = root / "events"
endpoint.unlink(missing_ok=True)
user = pwd.getpwnam("user").pw_uid
with socket.socket(socket.AF_UNIX) as server:
    server.bind(str(endpoint))
    os.chown(endpoint, user, -1)
    endpoint.chmod(0o600)
    server.listen()
    with (root / "saves.jsonl").open("a", buffering=1) as log:
        log.write('{"ready":true}\n')
        while True:
            client, _ = server.accept()
            with client:
                try:
                    pid, uid, _ = struct.unpack(
                        "3i",
                        client.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12),
                    )
                    if uid != user:
                        continue
                    # The kernel checks the reader's real UID on some runtimes.
                    # Drop all IDs in a child. Keep the log in the parent only.
                    peer = subprocess.run(
                        ["/usr/bin/readlink", f"/proc/{pid}/exe"],
                        user=user, group=pwd.getpwnam("user").pw_gid, extra_groups=[],
                        capture_output=True, text=True, timeout=2,
                    )
                    if peer.returncode:
                        raise OSError("could not identify the saving application")
                    if peer.stdout.strip() != "/opt/sabaki/sabaki":
                        continue
                    client.settimeout(2)
                    record = json.loads(client.makefile("rb").readline(2048))
                    log.write(json.dumps(record, separators=(",", ":")) + "\n")
                except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
                    print(f"Sabaki recorder failed: {exc}", flush=True)
                    log.write('{"error":true}\n')
