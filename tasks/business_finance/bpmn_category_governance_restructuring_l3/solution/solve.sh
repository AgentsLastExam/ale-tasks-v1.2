#!/usr/bin/env bash
# Reference solution: the v1.1 reference bundle (Solution A, peer-owner-led committee) as this
# rebuild repaired it (functional Rule 28 kill switches, the Rule 30 latch guard, the exit for an
# unresolved compliance crisis, citations of elements that exist, execution feedback and a senior
# rejection replanning through the bounded retry; see task.toml), written where
# the agent writes its own. Before that, it uses the machine's Flowable service as the agent
# would: it deploys the BPMN and drives scenario N01 to main_end over the REST API, so a broken
# service fails the oracle instead of passing unnoticed.
set -euo pipefail
output=/media/user/data/agenthle/business_finance/bpmn_category_governance_restructuring_l3/base/output
manifest=/media/user/data/agenthle/business_finance/bpmn_category_governance_restructuring_l3/base/input/starter_project/test_scenarios_L3.json
python3 - assets/modified_process.bpmn20.xml "$manifest" <<'PY'
import json, sys, time
import requests

api = "http://localhost:8080/flowable-task/process-api/"
s = requests.Session()
s.auth = ("admin", "test")
for _ in range(150):
    try:
        if s.get(api + "management/engine", timeout=5).ok:
            break
    except requests.RequestException:
        pass
    time.sleep(2)
else:
    sys.exit("Flowable did not answer")
xml = open(sys.argv[1], "rb").read()
dep = s.post(api + "repository/deployments", files={"deployment": ("modified_process.bpmn20.xml", xml, "application/xml")})
dep.raise_for_status()
defs = s.get(api + "repository/process-definitions", params={"deploymentId": dep.json()["id"]}).json()["data"]
assert [d["key"] for d in defs] == ["zMBCategoryGovernance_modified_L3"], defs
n01 = next(x for x in json.load(open(sys.argv[2]))["scenarios"] if x["id"] == "N01")
roles = ["mbTeamLead", "mbMerchantOpsLead", "mbBusinessAnalyst", "peerCategoryOwner_Beauty", "logisticsCoordinator",
         "zSeniorLead", "complianceOfficer", "interimCommitteeChair"]
start = {r: "admin" for r in roles}
start.update(n01["input_variables"])
start.update({"abTestEnabled": True, "freeTrialEnabled": True, "newMerchantAdmissionEnabled": True, "complianceHandled": False})
pi = s.post(api + "runtime/process-instances", json={
    "processDefinitionId": defs[0]["id"],
    "variables": [{"name": k, "value": v} for k, v in start.items()]})
pi.raise_for_status()
pid = pi.json()["id"]
for _ in range(60):
    tasks = s.get(api + "runtime/tasks", params={"processInstanceId": pid}).json()["data"]
    if not tasks:
        break
    task = sorted(tasks, key=lambda t: (t["createTime"], t["id"]))[0]
    outputs = n01["task_outputs"].get(task["taskDefinitionKey"], {})
    if task["taskDefinitionKey"] == "team_executes_plan":  # the replay's defaults for the execution task
        outputs = {"out_execution_report": "completed", "out_execution_needs_replan": False, **outputs}
    done = s.post(api + "runtime/tasks/" + task["id"], json={
        "action": "complete", "variables": [{"name": k, "value": v} for k, v in outputs.items()]})
    done.raise_for_status()
ends = [a["activityId"] for a in s.get(api + "history/historic-activity-instances",
        params={"processInstanceId": pid, "activityType": "endEvent", "size": 100}).json()["data"]]
assert "main_end" in ends, ends
print("Flowable replay of N01 reached main_end")
PY
mkdir -p "$output"
cp assets/modified_process.bpmn20.xml assets/structural_changes.json assets/business_rules_compliance.json \
  assets/test_results.json assets/design_decisions.md "$output/"
