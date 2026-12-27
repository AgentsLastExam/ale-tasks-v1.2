#!/usr/bin/env bash
# Flowable starts with the machine (supervisord) with an empty in-memory database. Wait until
# its REST API answers, then deploy the original process (monthlyProductionScheduling_original),
# which the task prompt says to keep and scenario S19 expects beside the modified one, so the
# agent starts with a working service holding the currently deployed process. Fail setup when
# Flowable never answers or refuses the deployment.
set -euo pipefail
/opt/python/bin/python3 - <<'PY'
import sys, time
import requests

api = "http://localhost:8080/flowable-task/process-api/"
bpmn = ("/media/user/data/agenthle/business_finance/bpmn_supply_disruption_l3/base/input/"
        "starter_project/original_process.bpmn20.xml")
session = requests.Session()
session.auth = ("admin", "test")
for _ in range(150):
    try:
        if session.get(api + "management/engine", timeout=5).status_code == 200:
            break
    except requests.RequestException:
        pass
    time.sleep(2)
else:
    sys.exit(f"Flowable did not answer at {api} within 300 s")
key = "monthlyProductionScheduling_original"
found = session.get(api + "repository/process-definitions", params={"key": key}, timeout=30)
found.raise_for_status()
if not found.json().get("data"):
    with open(bpmn, "rb") as handle:
        deployed = session.post(
            api + "repository/deployments",
            files={"file": ("original_process.bpmn20.xml", handle.read(), "application/xml")},
            timeout=60,
        )
    deployed.raise_for_status()
    found = session.get(api + "repository/process-definitions", params={"key": key}, timeout=30)
    found.raise_for_status()
    if not found.json().get("data"):
        sys.exit("the original process definition is missing after its deployment")
PY
