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
mkdir -p "$output"
cp assets/modified_process.bpmn20.xml assets/structural_changes.json assets/business_rules_compliance.json \
  assets/design_decisions.md "$output/"
sed -i \
  '/<flowNodeRef>gw_escalation_tier</s#$#<flowNodeRef>gw_expedited_tier</flowNodeRef>#; s/critical -> senior; else -> replan loop/critical rejection -> terminal; else -> bounded retry/; /id="flow_tier_not_critical"/s/targetRef="team_joint_mature_plan_preparation"/targetRef="gw_joint_plan_retry"/; /id="flow_decision_expedited"/s/targetRef="senior_lead_expedited_decision"/targetRef="gw_expedited_tier"/; /<exclusiveGateway id="gw_escalation_tier"/a\
    <exclusiveGateway id="gw_expedited_tier" default="expedite_retry"/>\
    <sequenceFlow id="expedite_retry" sourceRef="gw_expedited_tier" targetRef="gw_joint_plan_retry"/>\
    <sequenceFlow id="expedite_critical" sourceRef="gw_expedited_tier" targetRef="senior_lead_expedited_decision"><conditionExpression xsi:type="tFormalExpression">${escalationTier == "critical"}</conditionExpression></sequenceFlow>' "$output/modified_process.bpmn20.xml"
sed -i 's/"target": "team_joint_mature_plan_preparation",/"target": "gw_joint_plan_retry",/; s/Every new exclusive gateway/Every new branching exclusive gateway/; s/"gateway": "gw_escalation_tier",/"gateway": "gw_escalation_tier", "expedite_gateway": "gw_expedited_tier",/; s/"gw_escalation_tier": "flow_tier_not_critical"/"gw_escalation_tier": "flow_tier_not_critical", "gw_expedited_tier": "expedite_retry"/' "$output/structural_changes.json"
sed -i 's/Only one of six decision-path outgoing flows routes to senior-lead terminal/Only expedite_critical among exclusive decision flows enters senior review/; s/Non-critical rejection loops back/Non-critical rejection goes through gw_joint_plan_retry before returning/' "$output/business_rules_compliance.json"
sed -i 's/`gw_escalation_tier` splits/`gw_expedited_tier` splits/; s/; non-critical default → back to/; non-critical default → bounded retry of/; s/counter <=3/counter <3/; s/every new exclusive gateway/every new branching exclusive gateway/; s/expedited → `gw_escalation_tier`; rejected (default) → `gw_joint_plan_retry` for replan/expedited → `gw_expedited_tier`; rejected → `gw_escalation_tier` for critical termination or bounded retry. Execution feedback and senior rejection also use `gw_joint_plan_retry`/; s/`out_escalation_tier`/`escalationTier`/' "$output/design_decisions.md"
python3 - "$output/modified_process.bpmn20.xml" "$manifest" <<'PY'
import json, sys, time
from collections import Counter
from pathlib import Path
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
scenarios = json.loads(Path(sys.argv[2]).read_text())["scenarios"]
n01 = next(case for case in scenarios if case["id"] == "N01")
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
counts = Counter(case["category"] for case in scenarios)
handoff = {
    "local_checks": "N01 reached main_end in a smoke test; full scenario assertions and probes not checked.",
    "total_scenarios": len(scenarios), "passed_scenarios": 0, "pass_rate": None,
    "scenarios_summary": {category: {"total": count, "passed": 0} for category, count in counts.items()},
    "scenarios": [{"scenario_id": case["id"], "category": case["category"], "pass": None} for case in scenarios],
}
Path(sys.argv[1]).with_name("test_results.json").write_text(json.dumps(handoff, indent=2))
print(handoff["local_checks"])
PY
