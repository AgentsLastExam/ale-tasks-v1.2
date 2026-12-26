"""Replay the scenario suite on the verifier's own Flowable 6.5.0 and judge each run (Section B).

v1.1 never ran the model: Section B counted the `pass` flags the agent wrote into
test_results.json. This replay deploys the candidate BPMN to the verifier's Flowable (a fresh
tenant), runs every replayed scenario of the manifest in tests/assets through the REST API and
judges each run from the engine's history. The contract, as the instruction states it:

- Start: role variables used in flowable:assignee / flowable:candidateUsers are "admin"; the
  default of every read-only (writable="false") form property that is not an out_* property is
  set under its id, its id without in_ and its flowable:variable binding (the sibling Task's
  rule), on the user tasks and the start events, the elements Flowable 6.5 reads form
  properties on.
- Completions: tasks are completed one at a time, oldest first. A task takes a scenario group
  (procurement_check_outcome, ...) when one of its writable form properties (writable is not
  "false") matches one of the group's fields by id, by id without in_/out_ or by
  flowable:variable binding, case and separators ignored. Each matching field is stored under
  the property's variable (its binding, else its id: what a form submission stores) and, when
  the id starts with in_ or out_, also under the id without that prefix, since the starter
  process and v1.1's data-flow checks treat in_x / out_x as one logical variable x. A group
  given as a list supplies one entry per completion of each task that takes it (the task's
  first completion takes the first entry), as the sibling Task's replay did per task ID.
  Defaults of writable properties are not applied.
- No guessing: when a task's writable output feeds the next gateway and neither the scenario
  nor an existing process variable supplies it, the scenario fails (a legal design the suite
  cannot drive). Engine errors the model causes fail the scenario; a model that keeps the
  engine busy fails the rest of the replay; only a Flowable that does not answer is an
  evaluation error.
- Timer scenarios (quality_inspection_timeout): when a task that takes
  quality_inspection_outcome and carries an interrupting timer boundary event is reached, that
  timer fires (its job is moved and executed) instead of the task completing.
- A group's decision is performed by the tasks that take its fields and the fewest other
  groups (a task declaring many other tasks' outputs, such as an initializer, takes the fields
  but does not stand for the decision); the assertions below count those tasks.
- Assertions: every run must end through the model's end events; the procurement check runs and
  the quality inspection is reached; a sourcing attempt, when one runs, finishes before the
  inspection starts; quality clearance, cost reviews and waiver decisions finish before
  capacity assessment starts (Rules 11, 12, 16);
  director reviews start only after a mix pre-validation finished (Rule 6). Then each
  scenario's `replay` object: `end` normal (the original endEvent, plan confirmation and both
  executions concurrent after confirmation and completed, no other end event) or escalation (an end event other than endEvent, no
  plan confirmation, an executive-role task completed); `ran` / `not_ran` groups; exact
  `visits`; `revalidated` (a capacity assessment starts after the last director review and finishes, Rule
  8); `timer`; `fields` that some completed task took; `joint_waiver` (two different completed
  tasks took the waiver decision, one only the QA Lead and one only the Supply Chain Lead can
  complete, Rule 12); `restriction_documented`; `roles_not_ran`; `variants`, further runs with
  groups replaced that must meet the same assertions.
- Joint waiver vetoes: a scenario asserting `joint_waiver` (S39) is replayed twice more on the
  rejected waiver's scenario (S41), once with the QA Lead's task rejecting and the Supply Chain
  Lead's accepting and once the other way round, every other task taking the waiver deciding
  rejected; each must meet S41's assertions, so either signer's rejection stops the material
  whichever signs first (Rule 12, "neither has unilateral waiver authority").
- Supplemental cases keep the base denominator. Cost decisions exercise both sides of each
  threshold and independent denials. Mix defects require correction before review, by a guard
  or an informed pre-validator. Evidence checks the handoffs against engine variable values.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
import time
import uuid
from collections import Counter
from typing import Callable

import requests

import scoring

MODIFIED_PROCESS_KEY = scoring.MODIFIED_PROCESS_KEY
TIMEOUT_FLAG = "quality_inspection_timeout"
WAIVER_GROUP = "quality_waiver_outcome"
VETO_SCENARIO = "S41"  # Grade B waiver rejected: the material takes the adjustment path
BY_SIGNER = "by_signer"  # a group value chosen by the completing task's sign-off role
FINANCE = 'cost_variance_review_outcome'
EXEC_COST = 'executive_cost_escalation_outcome'
PRECHECK = 'mix_feasibility_outcome'
RELEASE = {'task_procurementExecution', 'task_factoryExecution'}
DECISIONS = {WAIVER_GROUP: 'waiver_decision', 'expedited_quality_outcome': 'expedited_decision',
             FINANCE: 'financial_approval', EXEC_COST: 'executive_cost_decision',
             'executive_waiver_outcome': 'waiver_granted', 'sc_director_review_outcome': 'feasibility_verdict',
             'channel_review_outcome': 'market_response'}


class EvaluationError(RuntimeError):
    """The verifier could not judge the candidate (Flowable down, bad manifest)."""


class CandidateFailure(RuntimeError):
    """The candidate cannot be run as the scenario requires."""


class CandidateHang(CandidateFailure):
    """The engine did not finish a step of the candidate's model in time while still answering."""


class FlowableResponseError(EvaluationError):
    def __init__(self, message: str, status: int, payload: dict):
        super().__init__(message)
        self.status = status
        self.payload = payload


def replayed(scenarios: list[dict]) -> list[dict]:
    return [row for row in scenarios if row.get("replayed", True)]


def validate_manifest(payload: dict) -> list[dict]:
    if not isinstance(payload, dict) or not isinstance(payload.get("scenarios"), list):
        raise EvaluationError("Evaluator manifest must be an object with scenarios")
    scenarios = payload["scenarios"]
    identities = [row.get("id") for row in scenarios if isinstance(row, dict)]
    if len(identities) != len(scenarios) or len(set(identities)) != len(identities):
        raise EvaluationError("Evaluator manifest has invalid or duplicate scenario IDs")
    for row in replayed(scenarios):
        expect = row.get("replay")
        if not isinstance(expect, dict) or expect.get("end") not in {"normal", "escalation"}:
            raise EvaluationError(f"Scenario {row['id']} has no replay assertions")
        for name, value in row.get("task_outputs", {}).items():
            if name == TIMEOUT_FLAG:
                continue
            if not isinstance(value, dict) and not (
                isinstance(value, list) and value and all(isinstance(v, dict) for v in value)
            ):
                raise EvaluationError(f"Invalid outputs {name} in scenario {row['id']}")
    return scenarios


def group_fields(scenarios: list[dict]) -> dict[str, set[str]]:
    """Every group's fields over the whole manifest (variants included)."""
    fields: dict[str, set[str]] = {}

    def add(outputs: dict):
        for name, value in outputs.items():
            if name == TIMEOUT_FLAG:
                continue
            for entry in value if isinstance(value, list) else [value]:
                fields.setdefault(name, set()).update(entry)

    for row in scenarios:
        add(row.get("task_outputs", {}))
        for variant in (row.get("replay") or {}).get("variants", []):
            add(variant)
    return fields


def _typed(value, kind: str):
    """The scenario value as a form submission of the property's type would store it."""
    kind = (kind or "").lower()
    try:
        if kind == "boolean":
            if isinstance(value, str):
                return value.strip().lower() == "true"
            return bool(value)
        if kind == "long" and not isinstance(value, bool):
            return int(value)
        if kind == "double" and not isinstance(value, bool):
            return float(value)
        if kind in {"string", "enum"} and not isinstance(value, str):
            return str(value).lower() if isinstance(value, bool) else str(value)
    except (TypeError, ValueError):
        return value
    return value


class Bindings:
    """What the replay needs to know about the candidate model."""

    def __init__(self, model: scoring.Model, fields: dict[str, set[str]]):
        self.model = model
        self.discovery = scoring.discover(model, fields)
        self.fields = fields
        self.performs: dict[str, set[str]] = {}
        for task in model.user_tasks:
            keys = {scoring.var_key(p.key) for p in model.writable(task)} | {
                scoring.var_key(p.variable) for p in model.writable(task) if p.binding
            }
            self.performs[task] = {g for g, names in fields.items() if keys & {scoring.var_key(n) for n in names}}
        self.role_variables = model.role_variables()

    def tasks_for(self, group: str) -> set[str]:
        """The tasks that perform a group's decision: of the tasks taking its fields, those taking
        the fewest groups (a task declaring many other tasks' outputs, such as an initializer,
        takes the fields but does not stand for the decision)."""
        if group == WAIVER_GROUP:
            return set(self.discovery['quality_waiver_tasks'])
        takers = [task for task, groups in self.performs.items() if group in groups]
        if not takers:
            return set()
        fewest = min(len(self.performs[t]) for t in takers)
        return {t for t in takers if len(self.performs[t]) == fewest}

    def initial_values(self) -> dict:
        values = {role: "admin" for role in self.role_variables}
        for prop in self.model.start_value_properties():
            value = _typed(prop.default, prop.type)
            names = {prop.id, re.sub(r"^in_", "", prop.id), prop.binding or ""}
            for name in sorted(n for n in names if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", n)):
                values.setdefault(name, value)
        return values

    def signer(self, task: str) -> str:
        """qa or sc for a task only the QA Lead or only the Supply Chain Lead can complete, else other."""
        qa, sc = self.model.authorized(task, "qa"), self.model.authorized(task, "supplychainlead")
        return "qa" if qa and not sc else "sc" if sc and not qa else "other"

    def submission(self, task: str, visit: int, outputs: dict) -> tuple[dict, set[str]]:
        """Values for the task's `visit`-th completion, and the scenario fields it took."""
        values: dict = {}
        taken: set[str] = set()
        for group in sorted(self.performs.get(task, ())):
            supplied = outputs.get(group)
            if supplied is None:
                continue
            if isinstance(supplied, dict) and BY_SIGNER in supplied:
                supplied = supplied[BY_SIGNER][self.signer(task)]
            if isinstance(supplied, list):
                if visit > len(supplied):
                    raise CandidateFailure(
                        f"{task} took {group} on completion {visit}; the scenario supplies {len(supplied)}"
                    )
                supplied = supplied[visit - 1]
            for prop in self.model.writable(task):
                keys = {scoring.var_key(prop.id), scoring.var_key(prop.binding or "")} - {""}
                matches = [name for name in supplied if scoring.var_key(name) in keys]
                if not matches:
                    continue
                if len({repr(supplied[m]) for m in matches}) > 1:
                    raise CandidateFailure(f"Conflicting scenario fields for {task}/{prop.id}")
                if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", prop.variable):
                    raise CandidateFailure(f"Unsupported form property variable {task}/{prop.variable}")
                for name in prop.stored_names:
                    values[name] = _typed(supplied[matches[0]], prop.type)
                taken.update(matches)
        return values, taken

    def unbound_routing_outputs(self, task: str, values: dict, existing: set[str]) -> list[str]:
        """Writable outputs of the task that the next gateway reads and nothing supplies."""
        read = set()
        for gateway in self.model.immediate_gateways(task):
            read |= self.model.condition_variables(gateway)
        listeners = self.model.expressions_text(task)
        unbound = []
        for prop in self.model.writable(task):
            names = set(prop.stored_names)
            if not names & read or names & set(values) or names & existing:
                continue
            if any(re.search(r"setVariable(?:Local)?\(\s*['\"]" + re.escape(n) + r"['\"]", listeners) for n in names):
                continue
            unbound.append(prop.variable)
        return sorted(unbound)


class Flowable:
    def __init__(self, api_url: str, *, timeout_s: float = 20):
        self.url = api_url.rstrip("/") + "/"
        self.session = requests.Session()
        self.session.auth = ("admin", "test")
        self.timeout_s = timeout_s

    def request(self, method: str, path: str, *, candidate: bool = False, **kwargs):
        try:
            response = self.session.request(
                method, self.url + path.lstrip("/"), timeout=kwargs.pop("timeout", self.timeout_s), **kwargs
            )
        except requests.Timeout as error:
            if candidate:
                self.request("GET", "management/engine", timeout=10)
                raise CandidateHang(f"Flowable did not finish {method} {path} within {self.timeout_s} s") from error
            raise EvaluationError(f"Flowable timed out: {error}") from error
        except requests.RequestException as error:
            if candidate:
                # The engine dropped the connection while running the model: if it comes back
                # (supervisord restarts a JVM that ran out of memory), the model crashed it.
                self.wait_ready(timeout_s=180)
                raise CandidateHang(f"Flowable dropped {method} {path} running the model: {error}") from error
            raise EvaluationError(f"Flowable transport unavailable: {error}") from error
        if response.status_code >= 400:
            message = f"Flowable {method} {path}: HTTP{response.status_code} {response.text[:2000]}"
            if response.status_code >= 500:
                try:
                    payload = response.json()
                except ValueError:
                    payload = {}
                raise FlowableResponseError(message, response.status_code, payload)
            if candidate and response.status_code in {400, 409, 422}:
                self.request("GET", "management/engine")
                raise CandidateFailure(message)
            raise EvaluationError(message)
        if not response.content:
            return {}
        try:
            return response.json()
        except ValueError as error:
            raise EvaluationError(f"Invalid Flowable JSON at {path}") from error

    def wait_ready(self, *, timeout_s: float = 300) -> dict:
        deadline = time.monotonic() + timeout_s
        last_error = None
        while time.monotonic() < deadline:
            try:
                return self.request("GET", "management/engine", timeout=5)
            except EvaluationError as error:
                last_error = error
            time.sleep(2)
        raise EvaluationError(f"Flowable did not become ready before deadline: {last_error}")

    def all(self, path: str, **params) -> list[dict]:
        rows: list[dict] = []
        while True:
            page = self.request("GET", path, params={**params, "start": len(rows), "size": 500})
            if not isinstance(page.get("data"), list) or not isinstance(page.get("total"), int):
                raise EvaluationError(f"Invalid Flowable pagination at {path}")
            rows.extend(page["data"])
            if len(rows) >= page["total"] or not page["data"]:
                return rows

    def engine_alive(self) -> bool:
        try:
            self.request("GET", "management/engine", timeout=10)
        except EvaluationError:
            return False
        return True

    def deploy(self, xml: bytes, tenant: str) -> dict:
        try:
            deployment = self.request(
                "POST", "repository/deployments", candidate=True, params={"tenantId": tenant},
                files={"deployment": ("modified_process.bpmn20.xml", xml, "application/xml")},
            )
        except FlowableResponseError as error:
            if not self.engine_alive():
                raise
            raise CandidateFailure(f"Flowable rejected the deployment: {error}") from error
        definitions = self.all("repository/process-definitions", deploymentId=deployment["id"])
        # The file may carry other processes as well (a copy of the original, say); the replay
        # runs the one with the required key.
        keyed = [d for d in definitions if d.get("key") == MODIFIED_PROCESS_KEY]
        if len(keyed) != 1:
            raise CandidateFailure(
                f"The deployment must hold the process {MODIFIED_PROCESS_KEY}; found "
                f"{[d.get('key') for d in definitions]}"
            )
        definition = keyed[0]
        resource_path = definition["resource"].split("/process-api/", 1)[-1]
        resource = self.request("GET", resource_path)
        content_path = resource["contentUrl"].split("/process-api/", 1)[-1]
        try:
            response = self.session.get(self.url + content_path, timeout=self.timeout_s)
            response.raise_for_status()
        except requests.RequestException as error:
            raise EvaluationError(f"Cannot verify deployed resource: {error}") from error
        digest = hashlib.sha256(xml).hexdigest()
        if hashlib.sha256(response.content).hexdigest() != digest:
            raise EvaluationError("Deployed resource differs from the candidate bytes")
        return {"deployment_id": deployment["id"], "process_definition_id": definition["id"],
                "tenant_id": tenant, "bpmn_sha256": digest}

    def variables(self, process_id: str) -> dict:
        rows = self.request("GET", f"runtime/process-instances/{process_id}/variables")
        if not isinstance(rows, list):
            raise EvaluationError("Invalid Flowable process-variable response")
        return {row['name']: row['value'] for row in rows}

    def recorded_variables(self, process_id: str) -> dict:
        rows = self.all('history/historic-variable-instances', processInstanceId=process_id)
        return {row['variable']['name']: row['variable']['value'] for row in rows if not row.get('taskId')}

    def fire_timer(self, process_id: str, boundary: str, deadline: float) -> dict:
        timers = [j for j in self.all("management/timer-jobs", processInstanceId=process_id)
                  if j.get("elementId") == boundary]
        if len(timers) != 1:
            raise CandidateFailure(f"Expected one waiting inspection timer {boundary}, found {len(timers)}")
        job = timers[0]
        self.request("POST", f"management/timer-jobs/{job['id']}", json={"action": "move"})
        timer_deadline = min(deadline, time.monotonic() + 20)
        while time.monotonic() < timer_deadline:
            history = self.all("history/historic-activity-instances", processInstanceId=process_id)
            if any(row.get("activityId") == boundary and row.get("endTime") for row in history):
                return {"timer_job": job["id"], "boundary": boundary}
            failed = self.failed_jobs(process_id)
            if failed:
                # The engine ran the timer and the model's path after it threw (an unknown
                # variable, say); Flowable retries such a job before dead-lettering it.
                raise CandidateFailure(f"The inspection timer's job failed in the engine: {failed[0][:300]}")
            time.sleep(0.2)
        raise EvaluationError("The moved timer produced no boundary history before the deadline")

    def failed_jobs(self, process_id: str) -> list[str]:
        messages = []
        for path in ("management/deadletter-jobs", "management/jobs", "management/timer-jobs"):
            for job in self.all(path, processInstanceId=process_id):
                if path.endswith("deadletter-jobs") or job.get("exceptionMessage"):
                    messages.append(str(job.get("exceptionMessage") or "dead-lettered"))
        return messages


def _candidate_engine_error(api: Flowable, error: FlowableResponseError) -> bool:
    """A 500 from a healthy engine during a candidate operation comes from the candidate's model."""
    return error.status == 500 and api.engine_alive()


def supplemental_cases(scenarios, scenario):
    by_id = {row['id']: row for row in scenarios}
    probes = {
        'S50': [('S50', 14.99), ('S50', 15)],
        'S49': [('S49', 15.01), ('S51', 22)],
        'S63': [('S63', 24.99), ('S63', 25)],
        'S64': [('S64', 25.01), ('S51', 30)],
    }
    for template, cost in probes.get(scenario['id'], []):
        case = copy.deepcopy(by_id[template])
        outputs = case['task_outputs']
        outputs['sourcing_attempt_outcome']['cost_variance_pct'] = cost
        if template == 'S51':
            if cost <= 25:
                del outputs[EXEC_COST]
                case['replay']['ran'].remove(EXEC_COST)
                case['replay']['not_ran'] = [EXEC_COST]
            else:
                outputs[FINANCE]['financial_approval'] = 'approved'
        yield {**case, 'id': scenario['id'], 'probe': f'cost:{cost}'}, outputs
    if scenario['id'] == 'S64':
        case = copy.deepcopy(by_id['S51'])
        case['task_outputs']['sourcing_attempt_outcome'] = copy.deepcopy(scenario['task_outputs']['sourcing_attempt_outcome'])
        case['task_outputs'][EXEC_COST] = copy.deepcopy(scenario['task_outputs'][EXEC_COST])
        yield {**case, 'id': scenario['id'], 'probe': 'finance_denied_executive_approved'}, case['task_outputs']
    if scenario['id'] == 'S59':
        for defect in ('total', 'prohibited'):
            for mode in ('automatic', 'manual'):
                case = copy.deepcopy(scenario)
                case.update(probe=f'mix:{defect}:{mode}', defect=defect, mode=mode)
                del case['replay']['visits'][PRECHECK]
                if mode == 'manual':
                    case['task_outputs'][PRECHECK] = [{'validation_result': 'fails'}, {'validation_result': 'passes'}]
                yield case, case['task_outputs']


def store(values, prop, value):
    for name in prop.stored_names:
        values[name] = _typed(value, prop.type)


def proposal(model, task, restricted, defect, values):
    shares = scoring.shares(model, task)
    if not scoring.numeric_proposal(model, task):
        return {}
    premium = [prop for prop in shares if any(re.search('premium|singleorigin|gradea', scoring.var_key(name))
               for name in prop.names)] or shares[:1]
    eligible = [prop for prop in shares if prop not in premium]
    if not eligible:
        return {}
    preferred = [prop for prop in eligible if any(re.search('concentrate|flavor|bulk', scoring.var_key(name))
                 for name in prop.names)]
    recipients = (preferred or eligible) if restricted else shares
    total = 99 if defect == 'total' else 100
    premium_share = 10 if defect == 'prohibited' else 0
    amounts = {prop.variable: 0 for prop in shares}
    amounts[premium[0].variable] = premium_share
    portion, remainder = divmod(total - premium_share, len(recipients))
    for index, prop in enumerate(recipients):
        amounts[prop.variable] = portion + int(index < remainder)
    for prop in shares:
        store(values, prop, amounts[prop.variable])
    for prop in model.writable(task):
        keys = {scoring.var_key(name) for name in prop.names}
        if prop.type in {'double', 'long'} and any('total' in key and re.search('mix|sku|share|pct', key) for key in keys):
            store(values, prop, total)
        if prop.type == 'string' and keys & {'mixproposal', 'adjustedmix', 'mixalternatives'}:
            store(values, prop, json.dumps(amounts, sort_keys=True))
    return amounts


class Evidence:
    def __init__(self, binding, scenario, outputs):
        self.binding = binding
        self.model = binding.model
        self.discovered = binding.discovery
        self.scenario = scenario
        self.audit = scenario['id'] in ('S60', 'S61', 'S62', 'S64', 'S67')
        self.outputs = outputs
        waiver = outputs.get(WAIVER_GROUP, {})
        self.restriction = waiver.get('waiver_rationale') if waiver.get('waiver_decision') == 'accepted' else None
        self.reasons = []
        self.restriction_names = set()
        self.proposals = 0
        self.amounts = {}
        self.checks = {}

    def require(self, key, passed):
        self.checks[key] = self.checks.get(key, True) and bool(passed)

    def supplement(self, task, values, fields):
        for group, field in DECISIONS.items():
            if group in self.outputs and task in self.binding.tasks_for(group):
                self.require('decision:' + field, field in fields)
        if task == scoring.PLAN:
            for prop in self.model.writable(task):
                if prop.id == 'out_plan_status':
                    store(values, prop, 'CONFIRMED')
        if self.restriction and task in self.discovered['restriction_producers'] and self.model.authorized(task, 'qa'):
            for prop in scoring.restriction_properties(self.model, task):
                store(values, prop, self.restriction)
                self.restriction_names.update(prop.stored_names)
        if task == self.discovered['mix_adjustment_task']:
            self.proposals += 1
            self.require('proposal_authority', self.model.authorized(task, 'scdirector'))
            defect = self.scenario.get('defect') if self.proposals == 1 else None
            self.amounts = proposal(self.model, task, bool(self.restriction), defect, values)
        for group, field in scoring.RATIONALES.items():
            if task not in self.binding.tasks_for(group) and not (
                    group == 'escalation_outcome' and task == self.discovered['escalation_task']):
                continue
            prop = scoring.reason_output(self.model, task, field)
            if not prop:
                if self.audit:
                    self.require('reason:' + task, False)
                continue
            supplied = self.outputs.get(group, {})
            if BY_SIGNER in supplied:
                supplied = supplied[BY_SIGNER][self.binding.signer(task)]
            reason = supplied.get(field) or {
                EXEC_COST: 'Executive assessment of sourcing premium against margin tolerance.',
                'executive_waiver_outcome': 'Executive review of supplier risk against delivery commitments.',
            }.get(group)
            if reason:
                store(values, prop, reason)
                fields.add(field)
            if self.audit:
                self.reasons.append((task, prop.variable, reason))

    def check_reason(self, task, variables):
        for owner, name, reason in self.reasons:
            if owner == task:
                self.require('reason:' + owner, reason and variables.get(name) == reason)

    def observe(self, task, variables):
        inputs = self.model.inputs(task)
        mix = self.discovered['mix_adjustment_task']
        pre = self.discovered['mix_precheck_task']
        if self.restriction and self.scenario['id'] in ('S40', 'S42', 'S59') and task in (
                mix, 'task_procurementExecution', scoring.CAPACITY, pre):
            names = self.restriction_names if task == scoring.CAPACITY else inputs & self.restriction_names
            if task != pre or self.scenario.get('mode') == 'manual':
                self.require('restrictions:' + task, any(variables.get(name) == self.restriction for name in names))
        if task == pre and self.scenario['id'] in ('S40', 'S59'):
            self.require('numeric_proposal', self.amounts and all(
                type(variables.get(name)) in (int, float) and variables[name] == value
                for name, value in self.amounts.items()))
            if self.scenario.get('mode') == 'manual':
                detail = json.dumps(self.amounts, sort_keys=True)
                visible = any(variables.get(name) == detail for name in inputs) or all(
                    any(variables.get(name) == self.amounts[prop.variable] for name in inputs.intersection(prop.stored_names))
                    for prop in scoring.shares(self.model, mix) if prop.variable in self.amounts)
                self.require('informed_prevalidation', self.amounts and visible and self.model.role_tags(pre))
        if task == mix and self.scenario['id'] in ('S52', 'S59'):
            for group, field in (('quality_inspection_outcome', 'material_grade'),
                                 ('sourcing_attempt_outcome', 'resolution_status'),
                                 ('sourcing_attempt_outcome', 'cost_variance_pct')):
                if field not in self.outputs[group]:
                    continue
                expected = self.outputs[group][field]
                self.require('mix_input:' + field, any(variables.get(name) == expected
                    for task_id in self.binding.tasks_for(group) for prop in self.model.writable(task_id)
                    if scoring.var_key(field) in {scoring.var_key(name) for name in prop.names}
                    for name in inputs.intersection(prop.stored_names)))
        if self.scenario.get('defect') and task in (
                self.discovered['sc_director_review_task'], self.discovered['sales_confirmation_task']):
            self.require('corrected_before_review', self.proposals == 2)
        if task in RELEASE:
            self.require('plan_confirmed', any(variables.get(prop.variable) == 'CONFIRMED'
                         for prop in self.model.writable(scoring.PLAN) if prop.id == 'out_plan_status'))

    def finish(self, recorded):
        for task, name, reason in self.reasons:
            self.require('reason:' + task, reason and recorded.get(name) == reason)
        if self.scenario.get('defect'):
            self.require('mix_corrected', self.proposals == 2 and self.amounts)
        return self.checks


def judge(binding: Bindings, scenario: dict, expect: dict, run: dict) -> dict:
    """The assertions of one run, from its history."""
    model = binding.model
    tasks = run["tasks"]
    done = [row for row in tasks if row.get("endTime") and not row.get("deleteReason")]

    def rows_of(group: str, finished: bool = True) -> list[dict]:
        owners = binding.tasks_for(group)
        return [row for row in (done if finished else tasks) if row["taskDefinitionKey"] in owners]

    def count(group: str) -> int:
        return len(rows_of(group))

    plan = [row for row in done if row["taskDefinitionKey"] == "task_monthlyPlanConfirmation"]
    ends = run["ends"]
    history = run["history"]
    model_ends = set(model.end_events)
    checks = {
        "instance_ended": bool(history.get("endTime"))
        and (not history.get("deleteReason") or history.get("endActivityId") in model_ends),
        "procurement_check_ran": count("procurement_check_outcome") > 0,
        "inspection_reached": bool(rows_of("quality_inspection_outcome", finished=False)),
    }
    capacity = [row for row in tasks if row['taskDefinitionKey'] == scoring.CAPACITY]

    def before(earlier, later):
        return bool(earlier and later) and all(
            left.get('endTime') and right.get('startTime') and left['endTime'] <= right['startTime']
            and right['id'] not in run['active_at_completion'].get(left['id'], set())
            for left in earlier for right in later)

    inspections = rows_of('quality_inspection_outcome', False)
    checks['procurement_before_inspection'] = before(rows_of('procurement_check_outcome'), inspections)
    if rows_of('sourcing_attempt_outcome'):
        checks['inspection_after_sourcing'] = before(rows_of('sourcing_attempt_outcome'), inspections)
    for group, role in scoring.DECISION_ROLES.items():
        checks['authority:' + group] = all(model.authorized(row['taskDefinitionKey'], role) for row in rows_of(group))
    checks['authority:waiver'] = all(binding.signer(row['taskDefinitionKey']) != 'other' for row in rows_of(WAIVER_GROUP))
    if scenario.get('veto'):
        checks['waiver_veto_exercised'] = any(binding.signer(row['taskDefinitionKey']) == scenario['veto']
                                               for row in rows_of(WAIVER_GROUP))
    if rows_of(FINANCE):
        checks['sourcing_before_finance'] = before(rows_of('sourcing_attempt_outcome'), rows_of(FINANCE))
    if rows_of(EXEC_COST):
        checks['finance_before_executive'] = before(rows_of(FINANCE), rows_of(EXEC_COST))
    outputs = scenario.get('task_outputs', {})
    proposals = [row for row in done if row['taskDefinitionKey'] == binding.discovery['mix_adjustment_task']]
    if scenario['id'] == 'S57':
        checks['proposal_limit'] = len(proposals) == expect['visits'][PRECHECK]
    if scenario.get('defect'):
        checks['corrected_mix_prevalidated'] = any(before(proposals, [row]) for row in rows_of(PRECHECK))
    if any(outputs.get(group, {}).get(DECISIONS[group]) == 'rejected' for group in (FINANCE, EXEC_COST)):
        checks['adjustment_after_cost_refusal'] = (before(rows_of(FINANCE) + rows_of(EXEC_COST), proposals)
                and any(before([proposal], rows_of(PRECHECK)) for proposal in proposals))
    if capacity:
        checks['authority:capacity'] = model.authorized(scoring.CAPACITY, 'supplychainlead')
        clearance = 'expedited_quality_outcome' if run['timer_fired'] else 'quality_inspection_outcome'
        checks['inspection_before_planning'] = before(rows_of(clearance), capacity)
        for group in (FINANCE, EXEC_COST, WAIVER_GROUP, 'executive_waiver_outcome'):
            if rows_of(group):
                checks[f'{group}_before_planning'] = before(rows_of(group), capacity)
    reviews = rows_of("sc_director_review_outcome", False) + rows_of("channel_review_outcome", False)
    if reviews:
        checks['prevalidated_before_review'] = before(rows_of(PRECHECK), reviews)
        checks['independent_reviews'] = any(
            any(row['id'] in active for row in rows_of('sc_director_review_outcome')) and
            any(row['id'] in active for row in rows_of('channel_review_outcome'))
            for active in run['active_at_completion'].values())
    released = [row for row in tasks if row['taskDefinitionKey'] in RELEASE]
    if expect["end"] == "normal":
        checks['authority:plan'] = model.authorized(scoring.PLAN, 'supplychainlead')
        checks['capacity_before_plan'] = before(capacity, plan)
        checks['parallel_release_after_plan'] = (len(released) == 2 and before(plan, released) and any(
            {row['id'] for row in released} <= active for active in run['active_at_completion'].values()))
        checks["end_normal"] = (
            "endEvent" in ends and not (ends - {"endEvent"})
            and bool(plan)
            and any(r["taskDefinitionKey"] == "task_procurementExecution" for r in done)
            and any(r["taskDefinitionKey"] == "task_factoryExecution" for r in done)
        )
    else:
        executive = [row for row in done if model.authorized(row['taskDefinitionKey'], 'executive')
                     and scoring._terminal(model, row['taskDefinitionKey'])]
        checks['end_escalation'] = bool(ends - {'endEvent'}) and 'endEvent' not in ends and not plan and not released and bool(executive)
    if scenario['id'] in ('S31', 'S32'):
        checks['director_veto'] = bool(checks.get('end_escalation') and checks.get('independent_reviews')
                                       and before(reviews, executive) and not any(before(reviews, [row]) for row in capacity))
    for group in expect.get("ran", []):
        checks[f"ran:{group}"] = count(group) > 0
    for group in expect.get("not_ran", []):
        checks[f"not_ran:{group}"] = count(group) == 0
    for group, number in expect.get("visits", {}).items():
        checks[f"visits:{group}={number}"] = count(group) == number
    if expect.get("revalidated"):
        checks['revalidated'] = any(before(reviews, [row]) for row in capacity if row in done)
    if expect.get("timer"):
        inspections = rows_of("quality_inspection_outcome", finished=False)
        cancelled = [r for r in inspections if r.get("endTime") and r.get("deleteReason")]
        checks["timer_fired"] = run["timer_fired"] and bool(cancelled) and not rows_of("quality_inspection_outcome")
    for name in expect.get("fields", []):
        checks[f"field:{name}"] = name in run["taken"]
    accepted = scenario.get('task_outputs', {}).get(WAIVER_GROUP, {}).get('waiver_decision') == 'accepted'
    if expect.get('joint_waiver') or accepted:
        signers = {r["taskDefinitionKey"] for r in rows_of("quality_waiver_outcome")}
        checks["joint_waiver"] = model.joint_signoff(signers)
    if expect.get('restriction_documented') or (accepted and scenario['id'] in ('S40', 'S59')):
        checks['restriction_documented'] = any(before(rows_of(WAIVER_GROUP), [row]) and before([row], capacity)
            for row in done if row['taskDefinitionKey'] in binding.discovery['restriction_producers']
            and model.authorized(row['taskDefinitionKey'], 'qa'))
    for role in expect.get("roles_not_ran", []):
        checks[f"role_not_ran:{role}"] = not any(model.has_role(r["taskDefinitionKey"], role) for r in done)
    return checks


def veto_cases(scenarios: list[dict], scenario: dict) -> list[tuple[dict, dict]]:
    """The joint-waiver scenario's veto runs: the rejected waiver's scenario with one signer
    rejecting and the other accepting, both ways round (see the module docstring)."""
    base = next(row for row in scenarios if row["id"] == VETO_SCENARIO)
    rejected = base["task_outputs"][WAIVER_GROUP]
    accepted = scenario["task_outputs"][WAIVER_GROUP]
    cases = []
    for qa, sc in ((rejected, accepted), (accepted, rejected)):
        outputs = copy.deepcopy(base["task_outputs"])
        outputs[WAIVER_GROUP] = {BY_SIGNER: copy.deepcopy({"qa": qa, "sc": sc, "other": rejected})}
        case = {**base, "id": scenario["id"], "veto": "qa" if qa is rejected else "sc"}
        cases.append((case, outputs))
    return cases


def run_case(api: Flowable, binding: Bindings, deployment: dict, scenario: dict, outputs: dict, *,
             timeout_s: float = 60, global_deadline: float = float("inf")) -> dict:
    result: dict = {"scenario_id": scenario["id"], "pass": False, "trace": []}
    evidence = Evidence(binding, scenario, outputs)
    active_at_completion = {}
    deadline = time.monotonic() + timeout_s
    visits: Counter = Counter()
    taken: set[str] = set()
    timer_fired = False
    try:
        try:
            process = api.request(
                "POST", "runtime/process-instances", candidate=True,
                json={
                    "processDefinitionId": deployment["process_definition_id"],
                    "businessKey": f"{deployment['tenant_id']}:{scenario['id']}",
                    "variables": [{"name": k, "value": v} for k, v in binding.initial_values().items()],
                },
            )
        except FlowableResponseError as error:
            if not _candidate_engine_error(api, error):
                raise
            raise CandidateFailure(f"Process start failed: {error.payload.get('exception', error)}") from error
        process_id = process["id"]
        result["process_instance_id"] = process_id
        inspection = {t for t, groups in binding.performs.items() if "quality_inspection_outcome" in groups}
        for _ in range(100):
            if time.monotonic() >= global_deadline:
                raise EvaluationError("Replay exhausted its global runtime budget")
            if time.monotonic() >= deadline:
                raise CandidateFailure("Scenario exceeded its runtime deadline")
            active = api.all("runtime/tasks", processInstanceId=process_id)
            if not active:
                break
            task = sorted(active, key=lambda row: (row.get("createTime", ""), row["id"]))[0]
            identity = task["taskDefinitionKey"]
            boundary = binding.model.inspection_timer(identity) if identity in inspection else None
            if boundary and outputs.get(TIMEOUT_FLAG) is True and not timer_fired:
                try:
                    fired = api.fire_timer(process_id, boundary, min(deadline, global_deadline))
                except FlowableResponseError as error:
                    if not _candidate_engine_error(api, error):
                        raise
                    raise CandidateFailure(f"Timer escalation failed: {error}") from error
                result["trace"].append({"action": "timer", **fired})
                timer_fired = True
                continue
            visits[identity] += 1
            active_at_completion[task['id']] = {row['id'] for row in active}
            if identity in RELEASE or scenario['id'] in ('S40', 'S42', 'S52', 'S59'):
                evidence.observe(identity, api.variables(process_id))
            values, fields = binding.submission(identity, visits[identity], outputs)
            evidence.supplement(identity, values, fields)
            unbound = binding.unbound_routing_outputs(identity, values, set())
            if unbound:
                unbound = binding.unbound_routing_outputs(identity, values, set(api.variables(process_id)))
            if unbound:
                raise CandidateFailure(f"No scenario value or process variable for {identity} outputs {unbound}")
            try:
                api.request(
                    "POST", f"runtime/tasks/{task['id']}", candidate=True,
                    json={"action": "complete",
                          "variables": [{"name": k, "value": v} for k, v in values.items()]},
                )
            except FlowableResponseError as error:
                if not _candidate_engine_error(api, error):
                    raise
                exception = error.payload.get("exception", "") if isinstance(error.payload, dict) else ""
                raise CandidateFailure(f"Completing {identity} failed: {str(exception)[:500]}") from error
            taken |= fields
            if evidence.reasons and evidence.reasons[-1][0] == identity:
                evidence.check_reason(identity, api.recorded_variables(process_id))
            result["trace"].append({"action": "complete", "task": identity, "values": values})
        else:
            raise CandidateFailure("Scenario exceeded 100 task completions")
        run = {
            "history": api.request("GET", f"history/historic-process-instances/{process_id}"),
            "tasks": api.all("history/historic-task-instances", processInstanceId=process_id),
            "timer_fired": timer_fired,
            "taken": taken,
            'active_at_completion': active_at_completion,
        }
        activities = api.all("history/historic-activity-instances", processInstanceId=process_id)
        run["ends"] = {r["activityId"] for r in activities if r.get("activityType") == "endEvent" and r.get("endTime")}
        checks = judge(binding, scenario, scenario['replay'], run)
        if scenario['id'] in ('S40', 'S52', 'S59'):
            checks['proposal_observed'] = evidence.proposals > 0 and bool(evidence.amounts)
        checks.update(evidence.finish(api.recorded_variables(process_id) if evidence.reasons else {}))
        result.update({
            "pass": all(checks.values()),
            "checks": checks,
            "completed": dict(Counter(r["taskDefinitionKey"] for r in run["tasks"]
                                      if r.get("endTime") and not r.get("deleteReason"))),
            "ends": sorted(run["ends"]),
        })
    except CandidateHang:
        raise
    except CandidateFailure as error:
        result["failure"] = str(error)
    if time.monotonic() >= global_deadline:
        raise EvaluationError("Replay exhausted its global runtime budget")
    return result


def run_suite(xml: bytes, manifest: dict, model: scoring.Model, *, api_url: str,
              progress: Callable[[dict], None] = lambda row: None, timeout_s: float = 1200,
              ready_timeout_s: float = 300) -> dict:
    """Replay every replayed scenario. Raises CandidateFailure when the model cannot be deployed."""
    scenarios = validate_manifest(manifest)
    binding = Bindings(model, group_fields(scenarios))
    api = Flowable(api_url)
    engine = api.wait_ready(timeout_s=ready_timeout_s)
    started = time.monotonic()
    deployment = api.deploy(xml, "ale-eval-" + uuid.uuid4().hex)
    results = []
    hang = None
    for scenario in replayed(scenarios):
        if hang:
            results.append({"scenario_id": scenario["id"], "pass": False, "failure": hang})
            continue
        runs = []
        variants = [scenario.get("task_outputs", {})]
        for override in scenario["replay"].get("variants", []):
            variants.append({**copy.deepcopy(scenario.get("task_outputs", {})), **copy.deepcopy(override)})
        cases = [(scenario, outputs) for outputs in variants]
        if scenario["replay"].get("joint_waiver"):
            cases += veto_cases(scenarios, scenario)
        cases.extend(supplemental_cases(scenarios, scenario))
        try:
            for case, outputs in cases:
                if case.get('mode') == 'manual' and runs[-1]['pass']:
                    continue
                run = run_case(api, binding, deployment, case, outputs, global_deadline=started + timeout_s)
                if 'probe' in case:
                    run['probe'] = case['probe']
                if case.get('mode') == 'manual' and run['pass']:
                    runs[-1]['manual_alternative_passed'] = True
                if "veto" in case:
                    run["veto"] = case["veto"]
                runs.append(run)
        except CandidateHang as error:
            hang = f"the engine stayed busy with the model: {error}"
            runs.append({"scenario_id": scenario["id"], "pass": False, "failure": hang})
        result = dict(runs[0])
        if len(runs) > 1:
            result["variants"] = runs[1:]
            result['pass'] = all(row['pass'] or row.get('manual_alternative_passed', False) for row in runs)
        progress({k: result.get(k) for k in ("scenario_id", "pass", "failure")})
        results.append(result)
    passed = sum(1 for r in results if r["pass"])
    return {
        "deployment": deployment,
        "engine": engine.get("version"),
        "duration_s": round(time.monotonic() - started, 1),
        "total": len(results),
        "passed": passed,
        "pass_rate": passed / len(results) if results else 0.0,
        "failed": [r["scenario_id"] for r in results if not r["pass"]],
        "engine_hang": hang,
        "scenarios": results,
        "binding": {task: sorted(groups) for task, groups in binding.performs.items() if groups},
        "performers": {group: sorted(binding.tasks_for(group)) for group in binding.fields},
    }
