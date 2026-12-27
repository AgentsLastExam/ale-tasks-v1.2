"""The reference solution's own scenario driver: deploy the model to the machine's Flowable and
run every scenario of the staged suite as the instruction describes, then write
test_results.json from what the engine recorded.

usage: drive.py <bpmn> <test_scenarios_L3.json> <test_results.json>
"""
import json
import re
import sys
import time
from collections import Counter

import requests
from lxml import etree

API = "http://localhost:8080/flowable-task/process-api/"
F = "{http://flowable.org/bpmn}"
B = "{http://www.omg.org/spec/BPMN/20100524/MODEL}"
s = requests.Session()
s.auth = ("admin", "test")


def key(name):
    return re.sub(r"[^a-z0-9]", "", re.sub(r"^(?:in|out)_", "", name or "").lower())


def get(path, **params):
    r = s.get(API + path, params=params, timeout=30)
    r.raise_for_status()
    return r.json()


def rows(path, **params):
    return get(path, size=1000, **params)["data"]


for _ in range(150):
    try:
        if s.get(API + "management/engine", timeout=5).ok:
            break
    except requests.RequestException:
        pass
    time.sleep(2)
else:
    sys.exit("Flowable did not answer")

bpmn_path, suite_path, out_path = sys.argv[1:4]
xml = open(bpmn_path, "rb").read()
root = etree.fromstring(xml)
writable, roles, timers = {}, set(), {}
for task in root.iter(B + "userTask"):
    props = []
    for fp in task.iter(F + "formProperty"):
        if fp.get("writable", "true") != "false":
            props.append((fp.get("id"), fp.get(F + "variable") or fp.get("variable"), fp.get("type", "")))
    writable[task.get("id")] = props
    m = re.fullmatch(r"\$\{(\w+)\}", task.get(F + "assignee") or "")
    if m:
        roles.add(m.group(1))
for be in root.iter(B + "boundaryEvent"):
    if be.find(B + "timerEventDefinition") is not None and be.get("cancelActivity", "true") != "false":
        timers[be.get("attachedToRef")] = be.get("id")

dep = s.post(API + "repository/deployments", files={"file": ("modified_process.bpmn20.xml", xml, "application/xml")}, timeout=60)
dep.raise_for_status()
definition = rows("repository/process-definitions", deploymentId=dep.json()["id"])[0]
original = rows("repository/process-definitions", key="monthlyProductionScheduling_original")
suite = json.load(open(suite_path, encoding="utf-8"))


def path_exists(source, target, limit=None):
    frontier = {source}
    visited = set()
    while frontier and limit != 0:
        visited |= frontier
        frontier = {flow.get('targetRef') for flow in root.iter(B + 'sequenceFlow')
                    if flow.get('sourceRef') in frontier} - visited
        if target in frontier:
            return True
        if limit is not None:
            frontier -= writable.keys()
            limit -= 1
    return False


def structural_check(identity):
    inspection = 'task_qualityInspection'
    if identity == 'S19':
        return bool(original) and definition['key'] == suite['process_definition_key']
    if identity == 'S65':
        return path_exists(timers.get(inspection), 'task_expeditedQualityDecision', 2)
    path = {'S20': ['task_skuSequencing', 'task_procurementAvailability', inspection, 'task_capacityConfirmation'],
            'S37': ['gw_sourcingOutcome', inspection, 'gw_qualityGrade', 'task_capacityConfirmation']}[identity]
    return all(path_exists(source, target) for source, target in zip(path, path[1:]))


def typed(value, kind):
    if kind == "double":
        return float(value)
    if kind == "long":
        return int(value)
    if kind == "boolean":
        return value if isinstance(value, bool) else str(value).lower() == "true"
    return value


def run(scenario, outputs):
    waiver = outputs.get('quality_waiver_outcome', {})
    restricted = waiver.get('waiver_decision') == 'accepted'
    shares = {'sku_premium_pct': 0 if restricted else 34, 'sku_standard_pct': 0 if restricted else 33,
              'sku_concentrate_pct': 100 if restricted else 33}
    outputs = {**outputs, 'proposal': {**shares, 'mix_proposal': json.dumps(shares)},
               'restrictions': {'material_restrictions': waiver.get('waiver_rationale', '')},
               'confirmation': {'plan_status': 'CONFIRMED'},
               'executive_reasons': {'executive_cost_rationale': 'Margin tolerance review of sourcing premium.',
                                     'executive_waiver_rationale': 'Supplier risk and delivery deadline review.'}}
    pi = s.post(API + "runtime/process-instances", json={
        "processDefinitionId": definition["id"],
        "variables": [{"name": r, "value": "admin"} for r in sorted(roles)]}, timeout=30)
    pi.raise_for_status()
    pid = pi.json()["id"]
    visits, fired = Counter(), False
    for _ in range(200):
        tasks = rows("runtime/tasks", processInstanceId=pid)
        if not tasks:
            break
        task = sorted(tasks, key=lambda t: (t["createTime"], t["id"]))[0]
        tid = task["taskDefinitionKey"]
        keys = {key(i): (i, v, t) for i, v, t in writable.get(tid, [])} | {key(v): (i, v, t) for i, v, t in writable.get(tid, []) if v}
        if outputs.get("quality_inspection_timeout") and not fired and "materialgrade" in keys and tid in timers:
            job = [j for j in rows("management/timer-jobs", processInstanceId=pid) if j["elementId"] == timers[tid]][0]
            s.post(API + f"management/timer-jobs/{job['id']}", json={"action": "move"}, timeout=30).raise_for_status()
            for _ in range(100):
                done = rows("history/historic-activity-instances", processInstanceId=pid, activityId=timers[tid])
                if done and done[0].get("endTime"):
                    break
                time.sleep(0.2)
            fired = True
            continue
        values = {}
        for group, supplied in outputs.items():
            if not isinstance(supplied, (dict, list)):
                continue
            names = {key(n) for e in (supplied if isinstance(supplied, list) else [supplied]) for n in e}
            if not names & set(keys):
                continue
            visits[group] += 1
            entry = supplied[min(visits[group], len(supplied)) - 1] if isinstance(supplied, list) else supplied
            for name, value in entry.items():
                if key(name) in keys:
                    pid_, var, kind = keys[key(name)]
                    values[var or pid_] = typed(value, kind)
                    bare = re.sub(r"^(?:in|out)_", "", pid_)
                    if bare != pid_:
                        values[bare] = typed(value, kind)
        s.post(API + f"runtime/tasks/{task['id']}", json={
            "action": "complete", "variables": [{"name": k, "value": v} for k, v in values.items()]}, timeout=30).raise_for_status()
    acts = sorted(rows("history/historic-activity-instances", processInstanceId=pid), key=lambda a: (a["startTime"], a["id"]))
    path = [a["activityId"] for a in acts if a["activityType"] in ("startEvent", "userTask", "endEvent", "boundaryEvent")]
    ends = {a["activityId"] for a in acts if a["activityType"] == "endEvent" and a.get("endTime")}
    history = get(f"history/historic-process-instances/{pid}")
    expected = scenario["replay"]["end"]
    ok = bool(history.get("endTime")) and (ends == {"endEvent"} if expected == "normal" else bool(ends - {"endEvent"}) and "endEvent" not in ends)
    return {"pass": ok, 'validation': 'instance completion and expected end event',
            "actual_path": path, "ended": bool(history.get("endTime")), "end_events": sorted(ends),
            "steps_executed": len(path), "timer_fired": fired}


results = []
for scenario in suite["scenarios"]:
    row = {"scenario_id": scenario["id"], "description": scenario["description"]}
    if not scenario.get("replayed", True):
        row.update({'pass': structural_check(scenario['id']), 'validation': 'deployment or graph reachability (not replayed)'})
    else:
        outputs = scenario.get("task_outputs", {})
        row.update(run(scenario, outputs))
        for variant in scenario["replay"].get("variants", []):
            extra = run(scenario, {**outputs, **variant})
            row["pass"] = row["pass"] and extra["pass"]
            row.setdefault("variant_paths", []).append(extra["actual_path"])
    results.append(row)
passed = sum(1 for r in results if r["pass"])
json.dump({"process_definition_key": definition["key"], "total_scenarios": len(results), "passed_scenarios": passed,
           "scenarios": results}, open(out_path, "w"), indent=2)
print(f"drove {len(results)} scenarios on Flowable, {passed} pass")
if passed != len(results):
    sys.exit("the reference model failed scenarios: " + ", ".join(r["scenario_id"] for r in results if not r["pass"]))
