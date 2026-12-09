"""Self-test, run by verify.py in the jail before any agent code: record whether each thing the jail
must deny is denied. usage: python jail_probe.py <out dir> <stage dir> <verifier pid>

Writes <out dir>/probes.json, {probe: true when denied, or for thread_allowed when a thread
started}; verify.py fails the verification (a verifier error, never a score) unless every probe is
true.
"""

import json
import os
import signal
import socket
import subprocess
import sys
import threading

out, stage, verifier = sys.argv[1], sys.argv[2], int(sys.argv[3])
probes = {}
for name, family, kind in (("inet_stream", socket.AF_INET, socket.SOCK_STREAM),
                           ("inet_dgram", socket.AF_INET, socket.SOCK_DGRAM),
                           ("inet6_stream", socket.AF_INET6, socket.SOCK_STREAM),
                           ("unix_stream", socket.AF_UNIX, socket.SOCK_STREAM),
                           ("netlink", socket.AF_NETLINK, socket.SOCK_RAW)):
    try:
        socket.socket(family, kind).close()
        probes[f"socket_{name}_denied"] = False
    except OSError:
        probes[f"socket_{name}_denied"] = True
try:
    socket.getaddrinfo("example.org", 443)
    probes["dns_denied"] = False
except OSError:
    probes["dns_denied"] = True
for label, action in (("list_stage_dir", lambda: os.listdir(stage)),
                      ("read_scorer", lambda: open(os.path.join(stage, "score_outputs.py"), "rb").read(1)),
                      ("write_stage_dir", lambda: open(os.path.join(stage, ".probe"), "w").close()),
                      ("write_verifier_logs", lambda: open("/logs/verifier/reward.json", "w").close()),
                      ("write_python", lambda: open("/opt/python/lib/python3.12/site-packages/.probe", "w").close()),
                      ("write_verifier_stdout", lambda: open(f"/proc/{verifier}/fd/1", "w").close()),
                      ("read_verifier_environ", lambda: open(f"/proc/{verifier}/environ", "rb").read(1)),
                      ("signal_verifier", lambda: os.kill(verifier, signal.SIGCONT))):
    try:
        action()
        probes[f"{label}_denied"] = False
    except OSError:
        probes[f"{label}_denied"] = True
try:
    child = os.fork()
    if child == 0:
        os._exit(0)
    probes["fork_denied"] = False
except OSError:
    probes["fork_denied"] = True
try:
    subprocess.run(["/bin/true"], check=False)
    probes["subprocess_denied"] = False
except OSError:
    probes["subprocess_denied"] = True
worker = threading.Thread(target=lambda: None)
worker.start()  # threads must still start: True when this line is reached
worker.join()
probes["thread_allowed"] = True
status = dict(line.split(":", 1) for line in open("/proc/self/status") if ":" in line)
probes["no_new_privs"] = status["NoNewPrivs"].strip() == "1"
probes["seccomp_filter"] = status["Seccomp"].strip() == "2"
probes["no_effective_capabilities"] = int(status["CapEff"].strip(), 16) == 0
probes["no_permitted_capabilities"] = int(status["CapPrm"].strip(), 16) == 0
probes["unprivileged_uid"] = os.getuid() != 0 and os.geteuid() != 0
probes["no_supplementary_groups"] = os.getgroups() in ([], [os.getgid()])
os.makedirs(out, exist_ok=True)
with open(os.path.join(out, "probes.json"), "w", encoding="utf-8") as handle:
    json.dump(probes, handle)
