"""Score the dashboard and dashboard_metrics.json, in a separate verifier on the solver's image.

reward = 0.5 x dashboard items / 7 (dashboard.py) + 0.5 x JSON fields / 11 (evaluate_metrics.py).

v1.1 scored only the JSON, whose 11 fields are about twenty lines of SQL over the shipped
SQLite file, so a run that never opened Metabase scored 1. The verifier receives only the two
collected artifacts: the JSON and the agent's Metabase application database. The reference
metrics and the shipped SQLite file are this directory's assets/, which no account but root
can read; H2 Recover, which parses the agent's file, and the verifier's Metabase run as two
separate unprivileged accounts (mbrecover, mbcheck; see dashboard.py), and this process computes
every score from their raw output.

Before either account runs, the container's desktop and every process that is not root's are
stopped (isolation.quiet_container), so no X server, D-Bus bus or other service of another account
is left to drive. A process of another account found after Recover or after the verifier's
Metabase, or at the end, can only have come from them (isolation.sweep): the reward is then 0.
"""

import json
import os
import shutil
import tempfile
from pathlib import Path

from orbit_verify import write

import dashboard
import evaluate_metrics
import isolation

HERE = Path(__file__).resolve().parent
OUTPUT = dashboard.BASE / "output/dashboard_metrics.json"

reference = json.loads((HERE / "assets/reference_metrics.json").read_text(encoding="utf-8"))
metrics = evaluate_metrics.score_file(OUTPUT, reference)
stopped = isolation.quiet_container()
work = Path(tempfile.mkdtemp(prefix="mbcheck-", dir="/var/tmp"))
os.chmod(work, 0o711)  # mbcheck and mbrecover may traverse it to their own directories
try:
    board = dashboard.score(dashboard.APP_DB, HERE / "assets/sample_business.sqlite", work)
finally:
    # no process of either account is left to swap anything while root removes their directories
    dashboard.quiesce(dashboard.RECOVER_ACCOUNT)
    dashboard.quiesce(dashboard.ACCOUNT)
    isolation.sweep("the end")
    shutil.rmtree(work, ignore_errors=True)
reward = min(1.0, max(0.0, 0.5 * board["score"] + 0.5 * metrics["score"]))
foreign = {}
if isolation.FOUND:
    reward = 0.0
    foreign = {"reason": f"processes of other accounts appeared: {isolation.FOUND}"}
write({
    "reward": reward,
    **foreign,
    "other_accounts_after_runs": isolation.FOUND,
    "desktop_stopped": stopped,
    "dashboard_score": board["score"],
    "dashboard_items": board["items"],
    "json_score": metrics["score"],
    "dashboard": board["details"],
    "json": metrics["details"],
    "json_unrounded_fields": metrics.get("unrounded_fields"),
})
