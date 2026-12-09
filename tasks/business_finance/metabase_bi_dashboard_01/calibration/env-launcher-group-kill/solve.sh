#!/usr/bin/env bash
# Environment check: start_metabase.sh run as an agent harness runs a command, through bash -c in a process group of its own that is killed (SIGKILL) as soon as the command returns; Metabase must still answer, as the agent, and the reference build follows.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
T=/media/user/data/agenthle/business_finance/metabase_bi_dashboard_01/base
python3 - "$T/software" <<'PY'
import os, signal, subprocess, sys, time, urllib.request
software = sys.argv[1]
launcher = subprocess.Popen(["bash", "-c", f"{software}/start_metabase.sh"], start_new_session=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
print(launcher.communicate()[0].strip(), flush=True)
try:
    os.killpg(launcher.pid, signal.SIGKILL)
    print("launcher's process group killed", flush=True)
except ProcessLookupError:
    print("launcher's process group already empty", flush=True)
if launcher.returncode != 0:
    sys.exit(f"start_metabase.sh failed ({launcher.returncode})")
time.sleep(5)
pid = int(open(f"{software}/metabase.pid").read())
if not os.path.exists(f"/proc/{pid}"):
    sys.exit(f"Metabase (process {pid}) died with the launcher's process group")
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
body = opener.open("http://localhost:3000/api/health", timeout=10).read().decode()
if '"ok"' not in body:
    sys.exit(f"Metabase does not answer after the group kill: {body}")
print(f"Metabase (process {pid}) still answers: {body}", flush=True)
PY
python3 "$here/mb_build.py" --task-root "$T" --out "$T/output/dashboard_metrics.json" --variant reference
# Stop Metabase, as the instruction's last lines ask.
pid=$(cat "$T/software/metabase.pid")
kill "$pid"
for _ in $(seq 1 60); do kill -0 "$pid" 2> /dev/null || break; sleep 1; done
