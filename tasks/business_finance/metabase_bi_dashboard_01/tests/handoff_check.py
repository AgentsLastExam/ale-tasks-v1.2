"""Build check of the Recover handoff (not part of scoring): run as root in this Task's image,
`python3 handoff_check.py` beside dashboard.py.

A deliverable cannot plant files in the verifier's Recover directory without running code as
the `mbrecover` account, so no calibration case can drive these plants. This stands in for
Recover with a process of that account that leaves a symlink to a root-only file, a directory or
a FIFO where Recover's script belongs, plus a child still running, and requires read_app_db to
refuse each without following, blocking or crashing, with no process of the account left.
It also reads the image's seed through the real Recover. Exit status 0 when all hold.
"""

import os
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dashboard  # noqa: E402

SEED = dashboard.SEED
PLANTS = {
    "symlink to a root-only file": "ln -s /etc/shadow metabase-app.h2.sql",
    "directory": "mkdir metabase-app.h2.sql",
    "FIFO": "mkfifo metabase-app.h2.sql",
}


def timeout(_signum, _frame):
    raise TimeoutError("read_app_db blocked")


def check(name, plant):
    work = Path(tempfile.mkdtemp(prefix="handoff-", dir="/var/tmp"))
    os.chmod(work, 0o711)
    real = dashboard._run_unprivileged

    def fake(argv, cwd, timeout, account=dashboard.ACCOUNT, filtered=False):
        # the account plants the object and leaves a process behind, then "Recover" ends
        return real(["/bin/sh", "-c", f"{plant}; (sleep 600 > /dev/null 2>&1 < /dev/null &); exit 0"], cwd=cwd, timeout=60,
                    account=account, filtered=filtered)

    dashboard._run_unprivileged = fake
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(120)
    try:
        tables, why = dashboard.read_app_db(SEED, work)
    finally:
        signal.alarm(0)
        dashboard._run_unprivileged = real
    uid = dashboard._account(dashboard.RECOVER_ACCOUNT)[0]
    left = dashboard._processes_of(uid)
    ok = tables is None and why.startswith("Recover failed") and not left
    print(f"{'ok ' if ok else 'FAIL'} {name}: {why!r}; processes of mbrecover left: {left}", flush=True)
    subprocess.run(["rm", "-rf", str(work)], check=False)
    return ok


def main():
    results = [check(name, plant) for name, plant in PLANTS.items()]
    work = Path(tempfile.mkdtemp(prefix="handoff-", dir="/var/tmp"))
    os.chmod(work, 0o711)
    tables, why = dashboard.read_app_db(SEED, work)
    subprocess.run(["rm", "-rf", str(work)], check=False)
    ok = tables is not None and len(tables.get("REPORT_CARD", [])) > 0
    print(f"{'ok ' if ok else 'FAIL'} the seed through Recover: {why or {k: len(v) for k, v in tables.items()}}")
    results.append(ok)
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
