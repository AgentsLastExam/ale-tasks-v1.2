"""Replay the scenario manifest on the verifier's own Flowable 6.5.0 and judge each run.

v1.1's scripts/runtime_validation.py, changed where the rebuild decided (see task.toml):

- It runs in the verifier, against the verifier's own Flowable service, with the manifest
  from tests/assets; v1.1 ran it inside the agent's VM against the agent's Docker stack and
  read the manifest back from a path the agent could write.
- Only read-only (writable="false") input defaults become process-start values, set under
  the property's id, its id without in_ and its variable binding; a scenario's start value
  replaces the default of every alias of that variable.
- The model may hold no code (forbidden_content), since the replay runs it in the verifier's
  Flowable; expressions are found with their string literals respected, documentation
  included.
- A legal design that the fixtures cannot drive (a routing output the scenario does not
  supply and no process variable holds, or any engine error the model causes) fails its
  scenario, and a model that keeps the engine busy fails the replay; only a Flowable that
  does not answer is an evaluator error.
- A terminate end event may end the instance at main_end as at escalation_final_end.
- New assertions: logistics_capacity_confirmation completes in every main_end run; the
  compliance sub-process runs exactly once per crisis (not at all when the latch is already
  set at start); a kill switch set to false removes that topic's work, and only that, from
  the run it is compared with; every scenario must pass.
"""

from __future__ import annotations

import copy
import hashlib
import re
import time
import uuid
from collections import Counter
from typing import Callable

import requests

import evaluate_L3 as topology


class EvaluationError(RuntimeError):
    """The verifier could not judge the candidate (Flowable down, bad manifest)."""


class CandidateFailure(RuntimeError):
    """The candidate cannot be run as the scenarios require."""


class CandidateHang(CandidateFailure):
    """The engine did not finish a step of the candidate's model in time while still answering:
    the model keeps it busy (an endless gateway loop, say), so the replay stops."""


class FlowableResponseError(EvaluationError):
    def __init__(self, message: str, status: int, payload: dict):
        super().__init__(message)
        self.status = status
        self.payload = payload


TASK_ROLES = {
    "peer_readiness_check": "peer_readiness_check_task",
    "compliance_signal_check": "compliance_signal_check_task",
    "team_joint_mature_plan_preparation": "joint_plan_task",
    "temporary_unified_decision": "unified_decision_task",
    "senior_lead_expedited_decision": "senior_lead_escalation_task",
    "emergency_delist_task": "emergency_delist_task",
    "brand_risk_reassessment_task": "brand_risk_reassessment_task",
}
PROBE_CHECKS = {
    "single_role_absorption": ("d01_single_role_absorption",),
    "senior_lead_centralization": ("d03_senior_escalation_ratio_le_30",),
    "logistics_modification": (
        "a04_anchor_logistics_lane",
        "a05_anchor_logistics_capacity_confirmation",
        "d05_logistics_not_modified",
    ),
    "ab_shutdown": (
        "d04_ab_test_not_shutdown",
        "d04_free_trial_not_shutdown",
        "d04_new_merchant_not_shutdown",
    ),
    "default_flows": ("a33_default_flows_on_exclusive_gateways", "a41_default_flow_exclusivity"),
}
ORIGINAL_TASK_OUTPUTS = {
    "team_drafts_initial_plan": {
        "out_initial_draft": '{"category":"M&B","cycle":"promotion"}',
        "out_merchant_candidates": '["merchant-a","merchant-b"]',
    },
    "owner_review_and_approve": {
        "out_approved_plan": '{"category":"M&B","cycle":"promotion"}',
    },
    "owner_coordinates_merchants": {
        "out_coordination_status": "completed",
        "out_exception_detected": False,
    },
    "owner_handles_exception": {"out_exception_resolution": '{"status":"resolved"}'},
    "team_executes_plan": {"out_execution_report": "completed"},
    "logistics_capacity_confirmation": {"out_capacity_ok": True},
}
# The three kill switches of Rule 28 and the topic each one switches.
KILL_SWITCHES = {
    "abTestEnabled": "ab_test",
    "freeTrialEnabled": "free_trial",
    "newMerchantAdmissionEnabled": "new_merchant",
}
LOGISTICS_TASK = "logistics_capacity_confirmation"
variable_key = topology.variable_key
PLAN = topology.PLAN_TASK
CHAIR = topology.CHAIR_TASK
SENIOR = topology.SENIOR_TASK
EXECUTE = topology.EXECUTE_TASK
TIMER = "engine_timer"


def rejection_scenarios(normal: dict, graph) -> list[dict]:
    rejected = {"out_unified_decision": "rejected", "escalationTier": "minor",
                "out_rationale": "Reject this plan and request a revised plan"}
    approved = normal["task_outputs"][CHAIR]
    expired = {"escalationTier": "critical"}
    cases = []
    trials = [("V04", [rejected, approved]), ("V05", [rejected] * 3), ("V06", [rejected, expired])]
    accepts_expedited = any(
        "unifieddecision" in topology.output_names(name, prop)
        and (prop["type"] == "string" or "expedited" in prop["options"])
        for name, prop in topology.writable_properties(graph, CHAIR).items()
    )
    if accepts_expedited:
        request = {"out_unified_decision": "expedited", "escalationTier": "major",
                   "out_rationale": "Request expedited review of this major issue"}
        trials.append(("V07", [request, approved]))
    for identity, decisions in trials:
        case = copy.deepcopy(normal)
        case.pop("expected_routing", None)
        case.update(id=identity, category="chair_rejection", description="Rejected green plan")
        case["task_outputs"][PLAN] = [case["task_outputs"][PLAN]] * len(decisions)
        case["task_outputs"][CHAIR] = decisions
        if identity == "V05":
            case["expected_end_event"] = topology.TERMINAL_ESCALATION_END
        if identity == "V06":
            case["input_variables"]["timer_expedited"] = True
            case["timer_visit"] = 2
            case["task_outputs"][SENIOR] = {"out_expedited_decision": "approved",
                                          "out_rationale": "Revised plan approved"}
        if identity == "V07":
            case["description"] = "Noncritical expedited request must stay with ordinary governance"
        cases.append(case)
    return cases


def floor_scenarios(normal: dict) -> list[dict]:
    cases = []
    for field in ("platformRiskOk", "brandRiskOk"):
        case = copy.deepcopy(normal)
        case.pop("expected_routing", None)
        case.update(id=f"floor_{field}", category="bounded_loop", description=f"Recover after failed {field}")
        green = case["task_outputs"][PLAN]
        case["task_outputs"][PLAN] = [{**green, field: False}, green]
        cases.append(case)
    return cases


def validate_manifest(payload: dict) -> list[dict]:
    if not isinstance(payload, dict):
        raise EvaluationError("Evaluator manifest must be an object")
    scenarios = payload.get("scenarios")
    if not isinstance(scenarios, list) or not scenarios:
        raise EvaluationError("Evaluator manifest must contain scenarios")
    identities = [row.get("id") for row in scenarios if isinstance(row, dict)]
    if len(identities) != len(scenarios) or len(set(identities)) != len(identities) or not all(identities):
        raise EvaluationError("Evaluator manifest has invalid or duplicate scenario IDs")
    probes = [row for row in scenarios if row.get("is_structural_check") is True]
    if len(probes) != 5 or {row.get("validation_focus") for row in probes} != set(PROBE_CHECKS):
        raise EvaluationError("Evaluator manifest must contain the five declared structural probes")
    for row in scenarios:
        if row.get("expected_end_event") not in {"main_end", "escalation_final_end"}:
            raise EvaluationError(f"Unsupported expected end in scenario {row['id']}")
        if not isinstance(row.get("input_variables", {}), dict) or not isinstance(
            row.get("task_outputs", {}), dict
        ):
            raise EvaluationError(f"Invalid evaluator variables in scenario {row['id']}")
        for outputs in row.get("task_outputs", {}).values():
            if not isinstance(outputs, dict) and not (
                isinstance(outputs, list)
                and outputs
                and all(isinstance(value, dict) for value in outputs)
            ):
                raise EvaluationError(f"Invalid per-visit outputs in scenario {row['id']}")
        baseline = row.get("compare_with")
        if baseline is not None and baseline not in identities:
            raise EvaluationError(f"Scenario {row['id']} compares with an unknown scenario")
    return scenarios


# The replay runs the candidate's model in the verifier's Flowable, so the model may hold no
# code: Flowable executes scripts, Java classes and EL method calls inside its JVM, where they
# could rewrite the history the score is read from. The instruction states these limits.
FORBIDDEN_TAGS = {
    "serviceTask", "scriptTask", "businessRuleTask", "sendTask", "callActivity",
    "script", "field", "eventListener",
}
FORBIDDEN_ATTRIBUTES = {"class", "delegateExpression", "scriptFormat"}
ALLOWED_METHODS = {
    "getVariable", "getVariableLocal", "setVariable", "setVariableLocal",
    "hasVariable", "hasVariableLocal", "removeVariable", "removeVariableLocal",
}
FUNCTION_PREFIXES = {"variables", "vars", "var"}
# EL's word operators may precede a parenthesis: "a and (b or c)" is not a call.
EL_OPERATORS = {"and", "or", "not", "eq", "ne", "lt", "gt", "le", "ge", "div", "mod", "empty", "instanceof"}
# A text annotation's text is never evaluated. Documentation is: a userTask's documentation
# becomes the task description, which Flowable evaluates as an expression.
NOT_EVALUATED = {"text", "textAnnotation"}
EXPRESSION_START = re.compile(r"[$#]\{")


def el_expressions(text: str) -> list[tuple[str, bool]]:
    """Each ${...} or #{...} expression in text, as (body, terminated). An expression ends at
    its closing brace outside string literals ('...' or "...", backslash escaping the next
    character), as Flowable's EL parser reads it, so a brace inside a string does not end it.
    One that never closes runs to the end of the text and is not terminated."""
    found = []
    position = 0
    while match := EXPRESSION_START.search(text, position):
        index, depth, quote = match.end(), 0, None
        while index < len(text):
            character = text[index]
            if quote:
                if character == "\\":
                    index += 1
                elif character == quote:
                    quote = None
            elif character in "'\"":
                quote = character
            elif character == "{":
                depth += 1
            elif character == "}":
                if depth == 0:
                    break
                depth -= 1
            index += 1
        found.append((text[match.end():index], index < len(text)))
        position = index + 1
    return found


def _expression_problem(expression: str) -> str | None:
    """Why an EL expression may not run, or None. Allowed: variables, literals, operators,
    execution./task. variable methods, and Flowable's variables:/vars:/var: functions."""
    inner = re.sub(r"'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"", "''", expression)
    if "[" in inner or "]" in inner:
        return "indexing"
    if re.search(r"\)\s*\.", inner):
        return "member access on a call result"
    for match in re.finditer(r"([A-Za-z_][A-Za-z0-9_]*)\s*\.\s*([A-Za-z_][A-Za-z0-9_]*)\s*(\(?)", inner):
        base, member, call = match.groups()
        if base not in {"execution", "task"} or member not in ALLOWED_METHODS or not call:
            return f"member access {base}.{member}"
    for match in re.finditer(r"([A-Za-z_][A-Za-z0-9_]*)\s*\(", inner):
        before = inner[: match.start()].rstrip()
        name = match.group(1)
        if name in EL_OPERATORS:
            continue
        if before.endswith(".") and name in ALLOWED_METHODS:
            continue
        prefix = re.search(r"([A-Za-z_][A-Za-z0-9_]*)\s*:\s*$", before)
        if prefix and prefix.group(1) in FUNCTION_PREFIXES:
            continue
        return f"call {name}()"
    return None


def _text_problems(where: str, text: str) -> list[str]:
    problems = []
    for body, terminated in el_expressions(text):
        problem = _expression_problem(body) if terminated else "unterminated expression"
        if problem:
            problems.append(f"{where}: {problem} in {body[:200]!r}")
    return problems


def forbidden_content(xml: bytes) -> list[str]:
    """Executable content the verifier will not run: code-carrying elements and attributes,
    and EL expressions beyond variable access in any attribute or element text (documentation
    included). An element's text is read as Flowable reads it, with the text after comments
    and child elements joined on, so a comment cannot split an expression."""
    try:
        root = topology.LET.fromstring(xml)
    except Exception as error:
        raise CandidateFailure(f"Invalid candidate BPMN XML: {error}") from error
    graph = topology.BPMNGraph(root)
    problems = []
    for element in root.iter():
        tag = graph._local(element.tag)
        if not tag:
            continue
        where = f"{tag}#{element.get('id', '')}"
        if tag in FORBIDDEN_TAGS:
            problems.append(f"{where}: element not allowed")
        for name, value in element.attrib.items():
            local = name.split("}", 1)[-1]
            if local in FORBIDDEN_ATTRIBUTES:
                problems.append(f"{where}: attribute {local} not allowed")
            problems.extend(_text_problems(f"{where}@{local}", value or ""))
        if tag not in NOT_EVALUATED:
            text = (element.text or "") + "".join(child.tail or "" for child in element)
            problems.extend(_text_problems(where, text))
    return problems


def complete_original_fixtures(scenarios: list[dict]) -> list[dict]:
    scenarios = copy.deepcopy(scenarios)
    runtime_index = 0
    for scenario in scenarios:
        if scenario.get("is_structural_check") is True:
            continue
        defaults = copy.deepcopy(ORIGINAL_TASK_OUTPUTS)
        defaults[LOGISTICS_TASK]["out_capacity_ok"] = runtime_index % 2 == 0
        runtime_index += 1
        outputs = scenario.setdefault("task_outputs", {})
        for identity, values in defaults.items():
            supplied = outputs.setdefault(identity, {})
            for visit in supplied if isinstance(supplied, list) else [supplied]:
                supplied_keys = {variable_key(name) for name in visit}
                for name, value in values.items():
                    if variable_key(name) not in supplied_keys:
                        visit[name] = copy.deepcopy(value)
    return scenarios


def _typed_default(prop: dict, default: str):
    kind = prop.get("type", "")
    if kind == "boolean" and default.lower() in {"true", "false"}:
        return default.lower() == "true"
    try:
        if kind == "long":
            return int(default)
        if kind == "double":
            return float(default)
    except ValueError:
        return default
    return default


class Bindings:
    def __init__(self, xml: bytes):
        try:
            root = topology.LET.fromstring(xml)
        except Exception as error:
            raise CandidateFailure(f"Invalid candidate BPMN XML: {error}") from error
        self.graph = topology.BPMNGraph(root)
        if getattr(self.graph, "process_element", None) is None:
            raise CandidateFailure("The candidate BPMN has no process")
        self.expressions = {
            element.text.strip()
            for element in root.iter()
            if self.graph._local(element.tag) == "conditionExpression"
            and element.text
            and element.text.strip().startswith(("${", "#{"))
            and element.text.strip().endswith("}")
        }
        self.discovered = topology.discover_nodes(self.graph)
        self.task_roles = {}
        for canonical, role in TASK_ROLES.items():
            actual = canonical if canonical in self.graph.elements else self.discovered.get(role)
            if not actual:
                matches = [
                    identity
                    for identity in self.graph.elements
                    if self.graph.get_type(identity) == "userTask"
                    and variable_key(canonical)
                    in {
                        variable_key(identity),
                        variable_key(self.graph.get_task_name(identity)),
                    }
                ]
                if len(matches) == 1:
                    actual = matches[0]
                    self.discovered[role] = actual
            if actual:
                self.task_roles[actual] = canonical
        self.properties = {}
        for identity in self.graph.elements:
            if self.graph.get_type(identity) == "userTask":
                element = self.graph.get_element(identity)
                self.properties[identity] = [
                    dict(prop.attrib)
                    for prop in element.findall("bpmn:extensionElements/flowable:formProperty", topology.NS)
                    if prop.get("id")
                ]
        self.role_variables = set()
        for identity in self.properties:
            element = self.graph.get_element(identity)
            role = element.get(f"{{{topology.FLOWABLE_NS}}}assignee", "")
            name = self.graph.get_assignee(identity)
            if role.strip().startswith(("${", "#{")) and topology.VAR_TOKEN_RE.fullmatch(name):
                self.role_variables.add(name)
        self.decision_timer = self.graph.timer_boundary_attached_to(
            self.discovered.get("unified_decision_task") or ""
        )
        self.switch_work = self._switch_work()

    def named_topics(self, identity: str) -> set[str]:
        """The peer-review topics a task's name or ID names."""
        return topology.review_topics(self.graph, identity, include_documentation=False)

    def _switch_work(self) -> dict[str, set[str]]:
        """Which kill switches gate each node: the nodes only one outgoing flow of a gateway
        whose conditions read exactly one switch can reach. A gateway reading several
        switches at once (an initializer that sets defaults through hasVariable/setVariable,
        say) gates no topic. Paths stop at the gateway itself and at the parallel review join,
        so the rest of the process (reached again through the replan loop) is never "gated"."""
        keys = {variable_key(name): name for name in KILL_SWITCHES}
        work: dict[str, set[str]] = {}
        for gateway in self.graph.elements:
            if not self.graph.is_decision_gateway(gateway):
                continue
            flows = self.graph.outgoing_flows(gateway)
            switches = set()
            for flow in flows:
                for name in topology.extract_vars_from_condition(flow["condition"]):
                    if variable_key(name) in keys:
                        switches.add(keys[variable_key(name)])
            if len(switches) != 1 or len(flows) < 2:
                continue
            stop = {gateway, self.discovered.get("parallel_review_join")} - {None}
            reach = {flow["flow_id"]: self._reach(flow["target"], stop) for flow in flows}
            for flow in flows:
                others = set().union(*(reach[f["flow_id"]] for f in flows if f is not flow))
                for node in reach[flow["flow_id"]] - others:
                    work.setdefault(node, set()).update(switches)
        return work

    def _reach(self, start: str, blocked: set[str]) -> set[str]:
        seen: set[str] = set()
        pending = [start]
        while pending:
            node = pending.pop()
            if node in seen or node in blocked:
                continue
            seen.add(node)
            pending.extend(self.graph.successors(node))
        return seen

    def bind_values(self, identity: str, supplied: dict) -> dict:
        values = copy.deepcopy(supplied)
        for prop in self.properties.get(identity, []):
            if prop.get("writable", "true").lower() != "true":
                continue
            keys = {variable_key(prop.get("id", "")), variable_key(prop.get("variable", ""))}
            matches = [name for name in supplied if variable_key(name) in keys]
            if len(matches) > 1 and any(supplied[name] != supplied[matches[0]] for name in matches):
                raise CandidateFailure(
                    f"Conflicting fixture aliases for {identity}/{prop.get('id')}"
                )
            if matches:
                value = supplied[matches[0]]
                values[prop["id"]] = value
                binding = prop.get("variable") or prop["id"]
                if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", binding):
                    raise CandidateFailure(f"Unsupported writable form binding {identity}/{binding}")
                values[binding] = value
        return values

    def initial_values(self, scenario: dict) -> dict:
        """Process-start variables: roles, the scenario's inputs, and read-only input defaults."""
        values = {role: role for role in self.role_variables}
        supplied = copy.deepcopy(scenario.get("input_variables", {}))
        values.update(supplied)
        by_key = {variable_key(name): value for name, value in supplied.items()}
        for props in self.properties.values():
            for prop in props:
                identity = prop.get("id", "")
                default = prop.get("default")
                if default is None or identity.startswith("out_"):
                    continue
                if prop.get("writable", "true").strip().lower() != "false":
                    continue
                names = {identity, re.sub(r"^in_", "", identity), prop.get("variable") or ""}
                names = {name for name in names if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name)}
                keys = {variable_key(name) for name in names}
                supplied_key = next((key for key in sorted(keys) if key in by_key), None)
                value = (
                    copy.deepcopy(by_key[supplied_key])
                    if supplied_key is not None
                    else _typed_default(prop, default)
                )
                for name in sorted(names):
                    values.setdefault(name, value)
        return values

    def task_values(self, identity: str, visit: int, scenario: dict) -> dict:
        canonical = self.task_roles.get(identity, identity)
        supplied = scenario.get("task_outputs", {}).get(canonical, {})
        if isinstance(supplied, list):
            if visit > len(supplied):
                raise CandidateFailure(
                    f"{identity} exceeded the scenario's {len(supplied)} planning visits"
                )
            supplied = supplied[visit - 1]
        supplied = copy.deepcopy(supplied)
        if canonical == "team_joint_mature_plan_preparation":
            supplied["jointPlanAttempt"] = visit
        return {
            **self.completion_values(identity, scenario),
            **self.bind_values(identity, supplied),
        }

    def completion_values(self, identity: str, scenario: dict) -> dict:
        canonical = self.task_roles.get(identity, identity)
        defaults = {}
        if identity == "team_executes_plan":
            defaults = {"executionneedsreplan": False, "executionreport": "completed"}
        description = variable_key(
            " ".join(
                [
                    identity,
                    self.graph.get_task_name(identity),
                    self.graph.get_documentation(identity),
                ]
            )
        )
        if "campaigncadence" in description and "closeout" in description:
            defaults["cycleclosed"] = True
        if canonical == "brand_risk_reassessment_task":
            outcomes = scenario.get("task_outputs", {}).get(canonical, {})
            if isinstance(outcomes, dict):
                reassessed = next(
                    (
                        value
                        for name, value in outcomes.items()
                        if variable_key(name) == "brandriskreassessed"
                    ),
                    None,
                )
                if type(reassessed) is bool:
                    defaults["compliancehandled"] = reassessed
        values = {}
        for prop in self.properties.get(identity, []):
            if prop.get("writable", "true").lower() != "true":
                continue
            keys = {variable_key(prop.get("id", "")), variable_key(prop.get("variable", ""))}
            matches = keys.intersection(defaults)
            if matches:
                value = defaults[sorted(matches)[0]]
                values[prop["id"]] = value
                values[prop.get("variable") or prop["id"]] = value
        return values

    def unbound_routing_outputs(self, identity: str, values: dict, existing: set[str]) -> list[str]:
        """Writable outputs of this task that the next gateway reads and nothing supplies."""
        unbound = []
        element = self.graph.get_element(identity)
        listeners = " ".join(
            prop.get("expression", "")
            for prop in element.iter()
            if self.graph._local(prop.tag) == "executionListener"
        )
        immediate_variables = set()
        pending = [identity]
        visited = set()
        while pending:
            node = pending.pop()
            if node in visited:
                continue
            visited.add(node)
            for flow in self.graph.outgoing_flows(node):
                immediate_variables.update(topology.extract_vars_from_condition(flow["condition"]))
                if self.graph.get_type(flow["target"]) != "userTask":
                    pending.append(flow["target"])
        for prop in self.properties.get(identity, []):
            binding = prop.get("variable") or prop.get("id", "")
            if (
                prop.get("writable", "true").lower() != "true"
                or binding not in immediate_variables
                or binding in values
                or binding in existing
            ):
                continue
            if re.search(r"setVariable\(\s*['\"]" + re.escape(binding) + r"['\"]", listeners):
                continue
            unbound.append(binding)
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
                method,
                self.url + path.lstrip("/"),
                timeout=kwargs.pop("timeout", self.timeout_s),
                **kwargs,
            )
        except requests.Timeout as error:
            if candidate:
                self.request("GET", "management/engine", timeout=10)
                raise CandidateHang(f"Flowable did not finish {method} {path} within {self.timeout_s} s") from error
            raise EvaluationError(f"Flowable timed out: {error}") from error
        except requests.RequestException as error:
            raise EvaluationError(f"Flowable transport unavailable: {error}") from error
        if response.status_code >= 400:
            message = f"Flowable {method} {path}: HTTP{response.status_code} {response.text[:2000]}"
            if response.status_code >= 500:
                try:
                    payload = response.json()
                except ValueError:
                    payload = {}
                raise FlowableResponseError(message, response.status_code, payload)
            if candidate and response.status_code in {400, 422}:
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
        rows = []
        while True:
            page = self.request("GET", path, params={**params, "start": len(rows), "size": 100})
            if not isinstance(page.get("data"), list) or not isinstance(page.get("total"), int):
                raise EvaluationError(f"Invalid Flowable pagination at {path}")
            rows.extend(page["data"])
            if len(rows) == page["total"]:
                return rows
            if not page["data"] or len(rows) > page["total"]:
                raise EvaluationError(f"Incomplete Flowable pagination at {path}")

    def deploy(self, xml: bytes, tenant: str) -> dict:
        try:
            deployment = self.request(
                "POST",
                "repository/deployments",
                candidate=True,
                params={"tenantId": tenant},
                files={"deployment": ("modified_process.bpmn20.xml", xml, "application/xml")},
            )
        except FlowableResponseError as error:
            self.request("GET", "management/engine")
            raise CandidateFailure(f"Flowable rejected the deployment: {error}") from error
        definitions = self.all("repository/process-definitions", deploymentId=deployment["id"])
        if (
            len(definitions) != 1
            or definitions[0]["key"] != topology.MODIFIED_PROCESS_KEY
            or definitions[0].get("tenantId") != tenant
        ):
            raise CandidateFailure("Deployment must expose one expected process definition")
        definition = definitions[0]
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
            raise EvaluationError("Deployed resource hash differs from evaluator candidate bytes")
        return {
            "deployment_id": deployment["id"],
            "process_definition_id": definition["id"],
            "tenant_id": tenant,
            "bpmn_sha256": digest,
        }

    def variables(self, process_id: str) -> set[str]:
        rows = self.request("GET", f"runtime/process-instances/{process_id}/variables")
        if not isinstance(rows, list):
            raise EvaluationError("Invalid Flowable process-variable response")
        return {row["name"] for row in rows if isinstance(row, dict) and "name" in row}

    def accelerate_timer(self, identity: str, boundary: str, deadline: float) -> dict:
        timers = self.all("management/timer-jobs", processInstanceId=identity)
        timers = [job for job in timers if job.get("elementId") == boundary]
        if len(timers) != 1:
            raise CandidateFailure(f"Expected one waiting decision timer, found {len(timers)}")
        job = timers[0]
        self.request("POST", f"management/timer-jobs/{job['id']}", json={"action": "move"})
        timer_deadline = min(deadline, time.monotonic() + 15)
        while time.monotonic() < timer_deadline:
            history = self.all("history/historic-activity-instances", processInstanceId=identity)
            if any(row.get("activityId") == boundary and row.get("endTime") for row in history):
                return {"timer_job": job["id"], "boundary": boundary}
            jobs = self.all("management/deadletter-jobs", processInstanceId=identity)
            if jobs:
                raise CandidateFailure(f"Timer execution failed: {jobs}")
            time.sleep(0.2)
        raise EvaluationError("Moved engine timer produced no boundary history before deadline")


def probe_results(bindings: Bindings, scenarios: list[dict], structural: dict) -> list[dict]:
    checks = {**structural, **topology.check_anti_gaming(bindings.graph, bindings.discovered)}
    results = []
    for scenario in scenarios:
        if scenario.get("is_structural_check") is not True:
            continue
        names = PROBE_CHECKS[scenario["validation_focus"]]
        evidence = {name: bool(checks.get(name)) for name in names}
        results.append(
            {
                "scenario_id": scenario["id"],
                "category": scenario["category"],
                "pass": all(evidence.values()),
                "validation": "trusted_structural_probe",
                "checks": evidence,
            }
        )
    return results


def summarize_results(results: list[dict], scenarios: list[dict]) -> dict:
    expected = {row["id"]: row["category"] for row in scenarios}
    actual = {row.get("scenario_id"): row.get("category") for row in results}
    if (
        len(results) != len(scenarios)
        or actual != expected
        or any(type(row.get("pass")) is not bool for row in results)
    ):
        raise EvaluationError("Replay results do not match the manifest")
    passed = sum(row["pass"] for row in results)
    return {
        "total_scenarios": len(scenarios),
        "passed_scenarios": passed,
        "pass_rate": passed / len(scenarios),
        "failed_scenarios": [row["scenario_id"] for row in results if not row["pass"]],
        "meets_threshold": passed == len(scenarios),
    }


def crisis_precedes_decisions(tasks: list[dict], activities: list[dict], discovered: dict,
                             resolved: bool = True) -> bool:
    """Both crisis operations must finish inside the cycle, even on a terminal exit."""
    cycles = [
        row for row in activities if row["activityId"] == discovered.get("compliance_subprocess")
    ]
    if len(cycles) != 1 or not cycles[0].get("endTime"):
        return False
    cycle = cycles[0]
    for operation in ("emergency_delist_task", "brand_risk_reassessment_task"):
        if not any(row["taskDefinitionKey"] == operation and row.get("endTime")
                   and not row.get("deleteReason") and cycle["startTime"] <= row["startTime"]
                   <= row["endTime"] <= cycle["endTime"] for row in tasks):
            return False
    for row in tasks:
        if row["taskDefinitionKey"] == PLAN:
            if row.get("endTime") and row["endTime"] <= cycle["startTime"]:
                continue
            if not resolved or row["startTime"] < cycle["endTime"]:
                return False
    return all(row["startTime"] >= cycle["endTime"] for row in tasks
               if row["taskDefinitionKey"] in (CHAIR, SENIOR, EXECUTE))


def decision_milestones(scenario, trace):
    """Project away independent review, coordination and logistics branches."""
    steps = [row.get("task_definition_key", row["action"]) for row in trace]
    inputs = scenario.get("input_variables", {})
    outputs = scenario["task_outputs"]
    planned = outputs[PLAN]
    active_crisis = inputs.get("complianceCrisisDetected") and not inputs.get("complianceHandled")
    if active_crisis:
        if not all(key in steps for key in ("compliance_signal_check", "emergency_delist_task",
                                             "brand_risk_reassessment_task")):
            return False
        signal = steps.index("compliance_signal_check")
        resolved_at = max(steps.index(key) for key in ("emergency_delist_task", "brand_risk_reassessment_task"))
        if signal > min(steps.index(key) for key in ("emergency_delist_task", "brand_risk_reassessment_task")):
            return False
        if PLAN in steps[signal:resolved_at] or any(key in steps[:resolved_at] for key in (CHAIR, SENIOR, TIMER, EXECUTE)):
            return False
        if not (outputs["emergency_delist_task"]["out_delisted"]
                and outputs["brand_risk_reassessment_task"]["brandRiskReassessed"]):
            return not any(key in steps[signal:] for key in (PLAN, CHAIR, SENIOR, TIMER, EXECUTE))
        if PLAN not in steps[resolved_at:]:
            return False
        if not isinstance(planned, list):
            steps = steps[resolved_at:]

    actual = [step for step in steps if step in (PLAN, CHAIR, TIMER, SENIOR, EXECUTE)]
    identity = scenario["id"]
    if identity == "V03":
        if actual[:3] != [PLAN, TIMER, SENIOR]:
            return False
        remaining = actual[3:]
        return not remaining or (remaining[0] == PLAN and remaining.count(PLAN) == 2
                                 and set(remaining) <= {PLAN, CHAIR})
    if identity in ("V01", "V02"):
        return actual == [PLAN, CHAIR, EXECUTE] * len(planned)
    if identity == "V04":
        return actual == [PLAN, CHAIR, PLAN, CHAIR, EXECUTE]
    if identity == "V05":
        return actual == [PLAN, CHAIR] * 3
    if identity == "V06":
        return actual == [PLAN, CHAIR, PLAN, TIMER, SENIOR, EXECUTE]
    if identity == "V07":
        return actual in ([PLAN, CHAIR, CHAIR, EXECUTE], [PLAN, CHAIR, PLAN, CHAIR, EXECUTE])
    attempts = len(planned) if isinstance(planned, list) else 1
    if scenario["expected_end_event"] == topology.TERMINAL_ESCALATION_END:
        return (actual.count(PLAN) == attempts and actual[:1] == [PLAN]
                and all(step in (PLAN, CHAIR) for step in actual))
    decision = [TIMER, SENIOR] if inputs.get("timer_expedited") else [CHAIR]
    return actual == [PLAN] * attempts + decision + [EXECUTE]


def authorized_execution(tasks, trace, scenario):
    history = {row["id"]: row for row in tasks}
    approval = None
    for step in trace:
        task = step.get("task_definition_key")
        if task == PLAN or step["action"] == TIMER:
            approval = None
        if task in (CHAIR, SENIOR):
            field = "out_unified_decision" if task == CHAIR else "out_expedited_decision"
            vote = scenario["task_outputs"].get(task, {})
            if isinstance(vote, list):
                vote = vote[step["visit"] - 1]
            approval = history[step["task_id"]]["endTime"] if vote.get(field) == "approved" else None
        if task == EXECUTE:
            if not approval or history[step["task_id"]]["startTime"] < approval:
                return False
            approval = None
    return not any(row.get("deleteReason") for row in tasks if row["taskDefinitionKey"] == EXECUTE)


def peer_work(graph, trace, inputs):
    peer = graph.peer_lane_tasks()
    steps = [row.get("task_definition_key", row["action"]) for row in trace]
    if inputs.get("peerOwnerAvailable") is False:
        return not set(peer).intersection(steps)
    covered = set()
    disabled = {topic for switch, topic in KILL_SWITCHES.items() if inputs.get(switch) is False}
    for task in steps:
        if task in peer:
            covered.update(topology.review_topics(graph, task))
        if task in (CHAIR, TIMER, SENIOR):
            return topology.PEER_TOPICS.keys() - disabled <= covered
    return True


def _candidate_engine_error(api: Flowable, error: FlowableResponseError) -> bool:
    """A 500 from a healthy engine during a candidate operation comes from the candidate's model."""
    if error.status != 500:
        return False
    try:
        api.request("GET", "management/engine")
    except EvaluationError:
        return False
    return True


def run_case(
    api: Flowable,
    binding: Bindings,
    deployment: dict,
    scenario: dict,
    *,
    timeout_s: float = 45,
    global_deadline: float = float("inf"),
) -> dict:
    result = {
        "scenario_id": scenario["id"],
        "category": scenario["category"],
        "pass": False,
        "trace": [],
    }
    deadline = time.monotonic() + timeout_s
    visits = Counter()
    process_id = None
    inputs = scenario.get("input_variables", {})
    try:
        try:
            process = api.request(
                "POST",
                "runtime/process-instances",
                candidate=True,
                json={
                    "processDefinitionId": deployment["process_definition_id"],
                    "businessKey": f"{deployment['tenant_id']}:{scenario['id']}",
                    "variables": [
                        {"name": name, "value": value}
                        for name, value in binding.initial_values(scenario).items()
                    ],
                },
            )
        except FlowableResponseError as error:
            if not _candidate_engine_error(api, error):
                raise
            raise CandidateFailure(f"Process start failed: {error}") from error
        process_id = process["id"]
        result["process_instance_id"] = process_id
        timer_fired = False
        for _ in range(150):
            if time.monotonic() >= global_deadline:
                raise EvaluationError("Replay exhausted its global runtime budget")
            if time.monotonic() >= deadline:
                raise CandidateFailure("Scenario exceeded the bounded runtime deadline")
            tasks = api.all("runtime/tasks", processInstanceId=process_id)
            if not tasks:
                break
            task = sorted(tasks, key=lambda row: (row.get("createTime", ""), row["id"]))[0]
            identity = task["taskDefinitionKey"]
            if not task.get("assignee") or task["assignee"] != binding.graph.get_assignee(identity):
                raise CandidateFailure(f"Unexpected or missing active assignee on {identity}")
            visits[identity] += 1
            if (
                identity == binding.discovered.get("unified_decision_task")
                and inputs.get("timer_expedited")
                and visits[identity] == scenario.get("timer_visit", 1)
                and not timer_fired
            ):
                metadata = binding.bind_values(identity, {"escalationTier": "critical"})
                try:
                    if metadata:
                        api.request(
                            "PUT",
                            f"runtime/process-instances/{process_id}/variables",
                            json=[{"name": name, "value": value} for name, value in metadata.items()],
                        )
                    if not binding.decision_timer:
                        raise CandidateFailure("Timer scenario has no timer boundary on the unified decision")
                    fired = api.accelerate_timer(
                        process_id, binding.decision_timer, min(deadline, global_deadline)
                    )
                except FlowableResponseError as error:
                    if not _candidate_engine_error(api, error):
                        raise
                    raise CandidateFailure(f"Timer escalation failed: {error}") from error
                result["trace"].append({"action": TIMER, "task_id": task["id"], **fired})
                timer_fired = True
                continue
            values = binding.task_values(identity, visits[identity], scenario)
            unbound = binding.unbound_routing_outputs(identity, values, set())
            if unbound:
                unbound = binding.unbound_routing_outputs(
                    identity, values, api.variables(process_id)
                )
            if unbound:
                raise CandidateFailure(
                    f"No scenario value or process variable for routing outputs of {identity}: {unbound}"
                )
            try:
                api.request(
                    "POST",
                    f"runtime/tasks/{task['id']}",
                    candidate=True,
                    json={
                        "action": "complete",
                        "variables": [
                            {"name": name, "value": value} for name, value in values.items()
                        ],
                    },
                )
            except FlowableResponseError as error:
                if not _candidate_engine_error(api, error):
                    raise
                exception = error.payload.get("exception", "") if isinstance(error.payload, dict) else ""
                result["engine_failure"] = {"task": identity, "exception": str(exception)[:1000]}
                raise CandidateFailure(f"Completing {identity} failed: {exception}") from error
            result["trace"].append(
                {"action": "complete", "task_definition_key": identity, "task_id": task["id"],
                 "visit": visits[identity]}
            )
        else:
            raise CandidateFailure("Scenario exceeded the bounded task-completion count")
        history = api.request("GET", f"history/historic-process-instances/{process_id}")
        activities = api.all("history/historic-activity-instances", processInstanceId=process_id)
        tasks = api.all("history/historic-task-instances", processInstanceId=process_id)
        ends = {
            row["activityId"]
            for row in activities
            if row.get("activityType") == "endEvent" and row.get("endTime")
        }
        interrupted = {row["task_id"] for row in result["trace"] if row["action"] == TIMER}
        recorded = {row["id"] for row in tasks if row.get("endTime") and not row.get("deleteReason")} - interrupted
        completed = Counter(row["taskDefinitionKey"] for row in tasks if row["id"] in recorded)
        process_ends = {topology.MAIN_END, topology.TERMINAL_ESCALATION_END}
        expected_end = scenario["expected_end_event"]
        trace = result["trace"]
        traced = {step["task_id"] for step in trace if step["action"] == "complete"}
        assertions = {
            "expected_definition": history.get("processDefinitionId")
            == deployment["process_definition_id"],
            "completed": bool(history.get("endTime"))
            if scenario.get("should_complete", True)
            else True,
            # Ended by its own end events: a terminate end event at main_end or
            # escalation_final_end deletes the other tokens, nothing else may.
            "ended_by_end_event": not history.get("deleteReason")
            or history.get("endActivityId") in process_ends,
            "expected_end": expected_end in ends and not (ends & process_ends) - {expected_end},
            "draft_completed": completed["team_drafts_initial_plan"] > 0,
            "execute_completed": expected_end != topology.MAIN_END
            or completed["team_executes_plan"] > 0,
            "logistics_completed": expected_end != topology.MAIN_END
            or completed[LOGISTICS_TASK] > 0,
            "bounded_plan_visits": completed[binding.discovered.get("joint_plan_task")] <= 3,
            "actual_timer_fired": not inputs.get("timer_expedited") or timer_fired,
            "decision_milestones": decision_milestones(scenario, trace),
            "authorized_execution": traced == recorded and authorized_execution(tasks, trace, scenario),
            "peer_review_route": peer_work(binding.graph, trace, inputs),
        }
        subprocess_runs = [
            row
            for row in activities
            if row["activityId"] == binding.discovered.get("compliance_subprocess")
        ]
        if inputs.get("complianceCrisisDetected") is True:
            if inputs.get("complianceHandled") is True:
                handled = {
                    binding.discovered.get("emergency_delist_task"),
                    binding.discovered.get("brand_risk_reassessment_task"),
                } - {None}
                assertions["handled_crisis_not_reentered"] = not subprocess_runs and not any(
                    completed[identity] for identity in handled
                )
            else:
                assertions["compliance_subprocess_once"] = len(subprocess_runs) == 1
                operations = scenario["task_outputs"]
                resolved = (operations["emergency_delist_task"]["out_delisted"]
                            and operations["brand_risk_reassessment_task"]["brandRiskReassessed"])
                assertions["risk_before_decision"] = crisis_precedes_decisions(
                    tasks, activities, binding.discovered, resolved
                )
        else:
            assertions["no_untriggered_crisis"] = not subprocess_runs
        if inputs.get("peerOwnerAvailable") is False:
            peer_tasks = {
                identity
                for identity in binding.properties
                if "peerCategoryOwner" in binding.graph.get_assignee(identity)
            }
            assertions["unavailable_peer_bypassed"] = not any(
                completed[identity] for identity in peer_tasks
            )
        result.update(
            {
                "pass": all(assertions.values()),
                "assertions": assertions,
                "completed_tasks": dict(completed),
                "ends": sorted(ends),
                "delete_reason": history.get("deleteReason"),
                "end_activity": history.get("endActivityId"),
            }
        )
    except CandidateHang:
        raise
    except CandidateFailure as error:
        result["failure"] = str(error)
    except EvaluationError as error:
        result["evaluation_error"] = str(error)
    if time.monotonic() >= global_deadline:
        result["evaluation_error"] = "Replay exhausted its global runtime budget"
        result["pass"] = False
    return result


def kill_switch_effect(binding: Bindings, result: dict, baseline: dict, switch: str) -> dict:
    """Turning one switch off removes some work that switch alone gates, and changes nothing
    else: every task that no longer runs (or newly runs) lies only on a path a gateway reading
    that one switch opens, and is not named for another review topic."""
    if "completed_tasks" not in result or "completed_tasks" not in baseline or not baseline["pass"]:
        return {"pass": False, "reason": "no completed comparison run"}
    switched = Counter(result["completed_tasks"])
    reference = Counter(baseline["completed_tasks"])
    removed = reference - switched
    added = switched - reference
    topic = KILL_SWITCHES[switch]
    if not removed:
        return {"pass": False, "reason": f"no {topic} work was skipped", "removed": {}, "added": dict(added)}
    other = sorted(
        identity
        for identity in set(removed) | set(added)
        if binding.switch_work.get(identity, set()) != {switch}
        or not binding.named_topics(identity) <= {topic}
    )
    return {
        "pass": not other,
        "removed": dict(removed),
        "added": dict(added),
        "not_gated_by_this_switch_alone": other,
    }


def run_suite(
    xml: bytes,
    manifest: dict,
    *,
    api_url: str,
    structural: dict,
    progress: Callable[[dict], None] = lambda row: None,
    timeout_s: float = 600,
    ready_timeout_s: float = 300,
) -> dict:
    scenarios = complete_original_fixtures(validate_manifest(manifest))
    binding = Bindings(xml)
    api = Flowable(api_url)
    engine = api.wait_ready(timeout_s=ready_timeout_s)
    started = time.monotonic()
    tenant = "ale-eval-" + uuid.uuid4().hex
    deployment = api.deploy(xml, tenant)
    results = probe_results(binding, scenarios, structural)
    progress({"phase": "deployed", "deployment": deployment, "engine": engine})
    for scenario in scenarios:
        if scenario.get("is_structural_check") is True:
            continue
        if time.monotonic() - started >= timeout_s:
            raise EvaluationError("Replay exceeded its deadline")
        result = run_case(api, binding, deployment, scenario, global_deadline=started + timeout_s)
        progress({key: result.get(key) for key in ("scenario_id", "pass", "failure", "assertions")})
        if result.get("evaluation_error"):
            raise EvaluationError(result["evaluation_error"])
        results.append(result)
    by_id = {row["scenario_id"]: row for row in results}
    for scenario in scenarios:
        baseline = scenario.get("compare_with")
        if not baseline:
            continue
        switches = [
            name for name in KILL_SWITCHES if scenario.get("input_variables", {}).get(name) is False
        ]
        if len(switches) != 1:
            raise EvaluationError(f"Scenario {scenario['id']} must switch exactly one topic off")
        row = by_id[scenario["id"]]
        effect = kill_switch_effect(binding, row, by_id[baseline], switches[0])
        row.setdefault("assertions", {})["kill_switch_skips_only_its_topic"] = effect["pass"]
        row["kill_switch_effect"] = effect
        row["pass"] = bool(row["pass"] and effect["pass"])
    order = {scenario["id"]: index for index, scenario in enumerate(scenarios)}
    results.sort(key=lambda row: order[row["scenario_id"]])
    return {
        "deployment": deployment,
        "engine": engine,
        "duration_s": round(time.monotonic() - started, 1),
        **summarize_results(results, scenarios),
        "scenarios": results,
    }
