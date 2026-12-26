"""Static sections of v1.1's L3 evaluator (A, C, D, E, F) over the candidate BPMN, rebuilt.

v1.1 (scripts/evaluate.py, evaluate_L2.py, evaluate_L3.py) found the new elements by English
name fragments ("inspection", "pre-validation"), the first match in XML order and hop limits,
which deducted about 0.09 from valid designs (audit F6). The check list and the section weights
are v1.1's; what changed:

- Discovery follows the replay contract instead of names: a task is the quality inspection when
  its writable form properties take the scenario field material_grade, the sourcing attempt when
  they take resolution_status, and so on (replay.group_fields); the capacity assessment is the
  anchored task_capacityConfirmation; a gateway belongs to a task when it is the first decision
  gateway after the task (through no other user task) whose conditions read the task's output
  variable; the mix adjustment is the user task right before the pre-validation; parallel review
  split and join are the parallel gateways around the two director reviews. Roles come from
  flowable:assignee / candidateUsers / candidateGroups. A writable property produces every name
  the replay stores it under (its flowable:variable binding, its id and its id without
  in_/out_), in discovery, producers and the cost output alike.
- The model is the process whose id is monthlyProductionScheduling_modified_L3; a file may also
  carry other processes (a copy of the original, say).
- Paths follow sequence flows plus boundary events (an attached event is a successor of its
  task) and sub-process bridges, with no hop limits.
- A3 needs the procurement check on a path from the start to the capacity assessment (v1.1
  also wanted it after SKU sequencing; the VP memo has procurement weigh in "before we do
  anything else"). A4/A7 need two or more outgoing flows (v1.1: exactly two, which a gateway
  with the mandated default plus two conditions failed). A9 accepts any executive-role task
  from which a separate end event, and never endEvent, is reachable (v1.1: the first executive
  task in XML order had to flow straight to an end). A11/A27/A28 accept a separate retry-limit
  gateway after the pre-validation gateway. A17 requires the joint sign-off Rule 12 states: two
  different waiver tasks, one only the QA Lead and one only the Supply Chain Lead can complete,
  initializer tasks not counted (v1.1: any waiver task). A19 requires the 48-hour duration Rule
  15 states. A18 and A27 use the replay (Grade C reached the adjustment path in S43; the
  bounded loop of S57 escalated after exactly three pre-validations on a counter the model
  maintains with execution.setVariable, whether or not a form also declares it); D13 compares
  replayed runs instead of probing with v1.1's private vocabulary. D14/E4 accept a variable
  from any upstream writable form property, from execution.setVariable in the model or from a
  start value (v1.1: an out_* name on an upstream task, or one of five counter names); E3
  accepts any upstream producer (v1.1: the last one in XML order). E1 checks every form
  property of the seven original user tasks (v1.1: the outputs of six). F4 accepts a task whose
  role matches any role its lane names (v1.1: only the first keyword in the lane name); F5
  accepts candidateUsers.
- Section C: each distinct modification cites a change; every rule cites a relevant enforcer
  (or an adjacent flow). Typed claims must match the BPMN. The cross-checks C30
  (Rule 17 guard), C32 (cost thresholds stated in rule_16/rule_21, in text or as JSON numbers,
  equal the cited gateways' compared thresholds) and C33 (rationale outputs on override tasks)
  join its denominator; v1.1 counted keys only.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter, deque
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path

from lxml import etree as LET

BPMN_NS = "http://www.omg.org/spec/BPMN/20100524/MODEL"
FLOWABLE_NS = "http://flowable.org/bpmn"
MODIFIED_PROCESS_KEY = "monthlyProductionScheduling_modified_L3"
CAPACITY = "task_capacityConfirmation"
PLAN = "task_monthlyPlanConfirmation"
MAIN_END = "endEvent"
ORIGINAL_ELEMENTS = {
    "startEvent", "task_salesDemand", "task_productionSchedule", "task_skuSequencing",
    CAPACITY, PLAN, "task_procurementExecution", "task_factoryExecution",
    "gw_parallel_split", "gw_parallel_join", MAIN_END,
}
# Every form property of the seven original user tasks (original_process.bpmn20.xml).
ORIGINAL_FORM_PROPERTIES = {
    "task_salesDemand": {"in_revenue_target", "in_gross_margin_target", "in_volume_target",
                         "in_product_mix_direction", "out_sku_demand", "out_delivery_rhythm",
                         "out_market_constraints"},
    "task_productionSchedule": {"in_sku_demand", "in_delivery_rhythm", "out_production_schedule",
                                "out_warehouse_rhythm"},
    "task_skuSequencing": {"in_production_schedule", "out_line_schedule", "out_changeover_plan"},
    CAPACITY: {"in_line_schedule", "in_changeover_plan", "in_production_schedule", "in_warehouse_rhythm",
               "out_capacity_status", "out_labor_status", "out_material_status",
               "out_cost_feasibility", "out_overall_verdict"},
    PLAN: {"in_capacity_status", "in_labor_status", "in_material_status", "in_cost_feasibility",
           "in_overall_verdict", "in_line_schedule", "in_sku_demand", "in_delivery_rhythm",
           "out_plan_id", "out_plan_status", "out_final_production_schedule",
           "out_final_sku_sequence", "out_material_orders", "out_warehouse_plan",
           "out_approval_date", "out_approved_by"},
    "task_procurementExecution": {"in_material_orders", "in_plan_id", "out_purchase_orders"},
    "task_factoryExecution": set(),
}
ORIGINAL_ROLE_ASSIGNMENTS = {
    "task_salesDemand": ("${salesLead}", "sales"),
    "task_productionSchedule": ("${productionLead}", "production"),
    "task_skuSequencing": ("${productionLead}", "production"),
    CAPACITY: ("${supplyChainLead}", "supplychain"),
    PLAN: ("${supplyChainLead}", "supplychain"),
    "task_procurementExecution": ("${procurementLead}", "procurement"),
    "task_factoryExecution": ("${productionLead}", "production"),
}
ANCHORS = dict.fromkeys(ORIGINAL_FORM_PROPERTIES, 'userTask') | {
    'startEvent': 'startEvent', MAIN_END: 'endEvent',
    'gw_parallel_split': 'parallelGateway', 'gw_parallel_join': 'parallelGateway',
}
ORIGINAL_TYPES = {
    'in_revenue_target': 'double', 'in_gross_margin_target': 'double', 'in_volume_target': 'long',
    'out_overall_verdict': 'enum', 'out_plan_status': 'enum', 'out_approval_date': 'date',
}
OPTIONAL_PROPERTIES = {
    'task_salesDemand': {'in_product_mix_direction', 'out_market_constraints'},
    CAPACITY: {'in_changeover_plan', 'in_warehouse_rhythm'},
    PLAN: {name for name in ORIGINAL_FORM_PROPERTIES[PLAN] if name.startswith('in_')} | {'out_warehouse_plan'},
    'task_procurementExecution': {'in_plan_id'},
}
AUTHORITY = {
    'executive': {'executive', 'executiverole', 'executivelead', 'ceo', 'chiefexecutiveofficer'},
    'qa': {'quality', 'qualityassurance', 'qualityassurancelead', 'qa', 'qalead'},
    'supplychainlead': {'supplychainlead', 'supplychain', 'supplychainplanninglead', 'planninglead'},
    'finance': {'financecontroller', 'finance', 'financemgmt'},
    'procurement': {'procurementlead', 'procurement'},
    'scdirector': {'supplychaindirector', 'supplychainmgmt'},
    'salesdirector': {'salesdirector', 'salesmgmt'},
}
DECISION_ROLES = {
    'procurement_check_outcome': 'procurement', 'sourcing_attempt_outcome': 'procurement',
    'quality_inspection_outcome': 'qa', 'expedited_quality_outcome': 'supplychainlead',
    'cost_variance_review_outcome': 'finance', 'executive_cost_escalation_outcome': 'executive',
    'executive_waiver_outcome': 'executive', 'escalation_outcome': 'executive',
    'channel_review_outcome': 'salesdirector', 'sc_director_review_outcome': 'scdirector',
}
RATIONALES = {
    'quality_waiver_outcome': 'waiver_rationale', 'expedited_quality_outcome': 'expedited_rationale',
    'escalation_outcome': 'escalation_rationale', 'executive_waiver_outcome': 'executive_waiver_rationale',
    'executive_cost_escalation_outcome': 'executive_cost_rationale',
}


def reason_output(model, task, field):
    reasons = [prop for prop in model.writable(task) if prop.type == 'string'
               and re.search('rationale|justification|reason', ' '.join(prop.names), re.I)]
    return next((prop for prop in reasons if var_key(field) in {var_key(name) for name in prop.names}),
                reasons[0] if len(reasons) == 1 else None)


REQUIRED_MODIFICATIONS = [f"modification_{n}" for n in range(1, 19)]
REQUIRED_RULES = (
    [f"rule_{n}" for n in range(1, 9)] + ["rule_8a"] + [f"rule_{n}" for n in range(9, 23)]
)
DECISION_TYPES = {"exclusiveGateway", "inclusiveGateway"}
NODE_TYPES = {
    "startEvent", "endEvent", "userTask", "serviceTask", "scriptTask", "businessRuleTask",
    "sendTask", "receiveTask", "manualTask", "task", "exclusiveGateway", "parallelGateway",
    "inclusiveGateway", "eventBasedGateway", "complexGateway", "callActivity", "subProcess",
    "intermediateCatchEvent", "intermediateThrowEvent", "boundaryEvent",
}
EL_WORDS = {"true", "false", "null", "empty", "not", "and", "or", "eq", "ne", "lt", "gt",
            "le", "ge", "div", "mod", "instanceof", "execution", "task"}
LEVELS = {"Unknown": 0, "Operational": 1, "Lead": 2, "Management": 3, "Executive": 4}


def var_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", re.sub(r"^(?:in|out)_", "", name or "").lower())


def local(tag) -> str:
    return tag.split("}", 1)[-1] if isinstance(tag, str) else ""


def parse_xml(xml: bytes):
    """Parse without DTDs, entities or network access."""
    parser = LET.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False)
    return LET.fromstring(xml, parser)


def el_bodies(text: str) -> list[str]:
    """The bodies of the ${...}/#{...} expressions in text (string literals respected)."""
    bodies = []
    position = 0
    while match := re.compile(r"[$#]\{").search(text or "", position):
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
        bodies.append(text[match.end():index])
        position = index + 1
    return bodies


def el_variables(text: str) -> set[str]:
    """Process variables an expression reads: bare identifiers, and getVariable('x') arguments."""
    found = set()
    for body in el_bodies(text):
        for m in re.finditer(r"(?:get|has)Variable(?:Local)?\(\s*['\"]([A-Za-z_]\w*)['\"]", body):
            found.add(m.group(1))
        inner = re.sub(r"'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"", "''", body)
        for m in re.finditer(r"(?<![\w.:])([A-Za-z_]\w*)\b(?!\s*\()(?!:)", inner):
            if m.group(1) not in EL_WORDS:
                found.add(m.group(1))
    return found


def el_numbers(text: str) -> list[float]:
    """The numbers an expression compares against: numeric literals that are not an operand of
    arithmetic (the 100 in `x / 100 > 0.15` scales, it is not a threshold)."""
    out = []
    for body in el_bodies(text):
        inner = re.sub(r"'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"", "''", body)
        for match in re.finditer(r"(?<![\w.])(\d+(?:\.\d+)?)(?![\w.])", inner):
            before, after = inner[:match.start()].rstrip(), inner[match.end():].lstrip()
            if re.search(r"(?:[-+*/%]|\bdiv|\bmod)$", before) or re.match(r"(?:[-+*/%]|div\b|mod\b)", after):
                continue
            out.append(float(match.group(1)))
    return out


def iso_duration_seconds(text: str) -> float | None:
    """Seconds in an ISO 8601 duration of days and time (P2D, PT48H, P1DT24H, PT2880M), or None."""
    match = re.fullmatch(r"P(?:(\d+(?:\.\d+)?)D)?(?:T(?:(\d+(?:\.\d+)?)H)?(?:(\d+(?:\.\d+)?)M)?(?:(\d+(?:\.\d+)?)S)?)?",
                         (text or "").strip().upper())
    if not match or not any(match.groups()):
        return None
    days, hours, minutes, seconds = (float(g) if g else 0.0 for g in match.groups())
    return ((days * 24 + hours) * 60 + minutes) * 60 + seconds


def set_variables(text: str) -> set[str]:
    return set(re.findall(r"setVariable(?:Local)?\(\s*['\"]([A-Za-z_]\w*)['\"]", text or ""))


@dataclass
class Prop:
    id: str
    binding: str | None
    type: str
    default: str | None
    writable: bool
    readable: bool
    required: bool
    choices: set[str]

    @property
    def input_name(self) -> str:
        return self.binding or self.id.removeprefix('in_')

    @property
    def variable(self) -> str:
        return self.binding or self.id

    @property
    def stored_names(self) -> list[str]:
        """The variables a completion stores this property's value under (replay contract): its
        binding, else its id, and, when the id starts with in_ or out_, the id without it (the
        starter process treats in_x / out_x as one logical variable x)."""
        names = [self.variable]
        bare = re.sub(r"^(?:in|out)_", "", self.id)
        if bare != self.id and bare not in names:
            names.append(bare)
        return names

    @property
    def names(self) -> set[str]:
        """Every name this property produces in the static checks: the names the replay stores
        it under plus its id (the id and the id without in_/out_ are one key)."""
        return {*self.stored_names, self.id}

    @property
    def key(self) -> str:
        return self.id


class Model:
    def __init__(self, root):
        self.root = root
        processes = [e for e in root.iter() if local(e.tag) == "process"]
        # A file may carry other processes too (a copy of the original, say); the model is the
        # one with the required key, as the deployment's definition with that key is.
        keyed = [p for p in processes if p.get("id") == MODIFIED_PROCESS_KEY]
        processes = keyed or processes
        self.process = processes[0] if processes else None
        self.process_key = self.process.get("id") if self.process is not None else None
        self.elements: dict[str, object] = {}
        self.types: dict[str, str] = {}
        self.all_ids: set[str] = set()
        self.flows: dict[str, tuple[str, str, str | None]] = {}
        self.forward: dict[str, list[str]] = {}
        self.reverse: dict[str, list[str]] = {}
        scope = self.process if self.process is not None else root
        for element in scope.iter():
            identity = element.get("id") if isinstance(element.tag, str) else None
            if identity:
                self.all_ids.add(identity)
            tag = local(element.tag)
            if tag in NODE_TYPES and identity:
                self.elements[identity] = element
                self.types[identity] = tag
                self.forward.setdefault(identity, [])
                self.reverse.setdefault(identity, [])
        for element in scope.iter():
            if local(element.tag) != "sequenceFlow":
                continue
            source, target = element.get("sourceRef", ""), element.get("targetRef", "")
            condition = None
            for child in element:
                if local(child.tag) == "conditionExpression":
                    text = "".join(child.itertext()).strip()
                    condition = text or None
            self.flows[element.get("id", f"flow{len(self.flows)}")] = (source, target, condition)
            self._edge(source, target)
        for identity, element in list(self.elements.items()):
            if self.types[identity] == "boundaryEvent" and element.get("attachedToRef"):
                self._edge(element.get("attachedToRef"), identity)
            if self.types[identity] == "subProcess":
                inner_starts = [c.get("id") for c in element if local(c.tag) == "startEvent" and c.get("id")]
                inner_ends = [c.get("id") for c in element if local(c.tag) == "endEvent" and c.get("id")]
                for start in inner_starts:
                    self._edge(identity, start)
                for _, target, _ in [f for f in self.flows.values() if f[0] == identity]:
                    for end in inner_ends:
                        self._edge(end, target)
        self.user_tasks = [i for i, t in self.types.items() if t == "userTask"]
        self.end_events = [i for i, t in self.types.items() if t == "endEvent"]
        self._props = {task: self._read_props(task) for task in self.user_tasks}
        # Flowable 6.5 reads form properties on user tasks and start events only.
        self.start_events = [i for i, t in self.types.items() if t == "startEvent"]
        self._start_props = {event: self._read_props(event) for event in self.start_events}

    def _edge(self, source, target):
        self.forward.setdefault(source, []).append(target)
        self.reverse.setdefault(target, []).append(source)

    # ---- attributes -------------------------------------------------------------------
    def attr(self, identity: str, name: str) -> str:
        element = self.elements.get(identity)
        if element is None:
            return ""
        for key, value in element.attrib.items():
            if local(key) == name:
                return value or ""
        return ""

    def _read_props(self, task: str) -> list[Prop]:
        props = []
        for element in self.elements[task].iter():
            if local(element.tag) != "formProperty" or not element.get("id"):
                continue
            attrs = {local(k): v for k, v in element.attrib.items()}
            binding = attrs.get("variable") or None
            props.append(Prop(
                id=attrs["id"], binding=binding,
                type=attrs.get("type", ""), default=attrs.get("default"),
                writable=(attrs.get("writable", "true").strip().lower() != "false"),
                readable=attrs.get('readable', 'true').lower() != 'false',
                required=attrs.get('required', 'false').lower() == 'true',
                choices={child.get('id') for child in element if local(child.tag) == 'value'},
            ))
        return props

    def properties(self, task: str) -> list[Prop]:
        return self._props.get(task, [])

    def writable(self, task: str) -> list[Prop]:
        return [p for p in self.properties(task) if p.writable]

    def start_value_properties(self) -> list[Prop]:
        """The properties whose defaults are start values (replay contract): every read-only
        (writable="false") form property that is not out_* and has a default, on the user tasks
        and on the start events, the elements Flowable 6.5 reads form properties on."""
        props = [p for task in self.user_tasks for p in self.properties(task)]
        props += [p for event in self.start_events for p in self._start_props[event]]
        return [p for p in props if p.default is not None and not p.writable and not p.id.startswith("out_")]

    def documentation(self, identity: str) -> str:
        element = self.elements.get(identity)
        if element is None:
            return ""
        return " ".join("".join(c.itertext()) for c in element if local(c.tag) == "documentation")

    def expressions_text(self, identity: str) -> str:
        element = self.elements.get(identity)
        if element is None:
            return ""
        parts = []
        for child in element.iter():
            if local(child.tag) in {"executionListener", "taskListener"}:
                parts.extend(v for k, v in child.attrib.items() if local(k) == "expression")
        return " ".join(parts)

    def all_expression_text(self) -> str:
        parts = []
        for element in (self.process if self.process is not None else self.root).iter():
            if not isinstance(element.tag, str):
                continue
            parts.extend(v for v in element.attrib.values() if v and ("${" in v or "#{" in v))
            if element.text and ("${" in element.text or "#{" in element.text):
                parts.append(element.text)
        return " ".join(parts)

    def role_tags(self, task: str) -> set[str]:
        tags = set()
        element = self.elements.get(task)
        if element is None:
            return tags
        for name in ("assignee", "candidateUsers", "candidateGroups"):
            for part in re.split(r"[,\s]+", element.get(f'{{{FLOWABLE_NS}}}{name}', '')):
                part = re.sub(r"^[$#]\{|\}$", "", part.strip())
                if part:
                    tags.add(var_key(part))
        return tags

    def has_role(self, task: str, role: str) -> bool:
        return bool(self.role_tags(task) & AUTHORITY[role])

    def authorized(self, task: str, role: str) -> bool:
        tags = self.role_tags(task)
        return bool(tags) and tags <= AUTHORITY[role]

    def takes_waiver(self, task: str) -> bool:
        return any(var_key(name) == 'waiverdecision' for prop in self.writable(task) for name in prop.names)

    def inputs(self, task: str) -> set[str]:
        return {prop.input_name for prop in self.properties(task) if prop.readable and not prop.writable}

    def level(self, task: str) -> str:
        best = "Unknown"
        for t in self.role_tags(task):
            if "executive" in t or t.startswith("exec") or "ceo" in t:
                name = "Executive"
            elif "director" in t or t.endswith("mgmt") or "finance" in t or "controller" in t:
                name = "Management"
            elif t in {"saleslead", "sales", "supplychainlead", "supplychain"}:
                name = "Lead"
            elif any(k in t for k in ("production", "procurement", "quality", "logistics")) or t == "qa":
                name = "Operational"
            else:
                continue
            if LEVELS[name] > LEVELS[best]:
                best = name
        return best

    def role_variables(self) -> set[str]:
        names = set()
        for task in self.user_tasks:
            for attr in ("assignee", "candidateUsers", "candidateGroups"):
                for body in el_bodies(self.attr(task, attr)):
                    if re.fullmatch(r"\s*[A-Za-z_]\w*\s*", body):
                        names.add(body.strip())
        return names

    def joint_signoff(self, tasks: set[str]) -> bool:
        """Rule 12's joint sign-off: two different tasks, one that only the QA Lead and one that
        only the Supply Chain Lead can complete (a task either role can complete is one person's
        sign-off, which "neither has unilateral waiver authority" rules out)."""
        if not all(self.takes_waiver(task) for task in tasks):
            return False
        qa = {task for task in tasks if self.authorized(task, 'qa')}
        sc = {task for task in tasks if self.authorized(task, 'supplychainlead')}
        return bool(qa and sc) and qa | sc == tasks

    def lane_of(self, task: str) -> str | None:
        for lane in (self.process if self.process is not None else self.root).iter():
            if local(lane.tag) != "lane":
                continue
            for ref in lane:
                if local(ref.tag) == "flowNodeRef" and (ref.text or "").strip() == task:
                    return lane.get("name") or lane.get("id") or ""
        return None

    # ---- graph --------------------------------------------------------------------------
    def outgoing(self, identity: str) -> list[tuple[str, str, str | None]]:
        return [(fid, t, c) for fid, (s, t, c) in self.flows.items() if s == identity]

    def incoming(self, identity: str) -> list[str]:
        return [fid for fid, (s, t, c) in self.flows.items() if t == identity]

    def reach(self, start: str, *, blocked=frozenset(), through_tasks: bool = True,
              include_start: bool = False) -> set[str]:
        """Nodes reachable from start (start itself only through a cycle, or with include_start).
        Without through_tasks, user tasks are reached but not passed."""
        seen: set[str] = set()
        pending = list(self.forward.get(start, []))
        while pending:
            node = pending.pop()
            if node in seen or node in blocked:
                continue
            seen.add(node)
            if not through_tasks and self.types.get(node) == "userTask":
                continue
            pending.extend(self.forward.get(node, []))
        if include_start:
            seen.add(start)
        return seen

    def reachable(self, source: str, target: str, **kw) -> bool:
        return target in self.reach(source, **kw)

    def is_decision(self, identity: str) -> bool:
        return self.types.get(identity) in DECISION_TYPES

    def condition_variables(self, gateway: str) -> set[str]:
        out = set()
        for _, _, condition in self.outgoing(gateway):
            out |= el_variables(condition or "")
        return out

    def next_gateways(self, task: str) -> list[str]:
        """Decision gateways reached from task through no other user task, nearest first."""
        order, seen = [], {task}
        queue = deque(self.forward.get(task, []))
        while queue:
            node = queue.popleft()
            if node in seen:
                continue
            seen.add(node)
            if self.is_decision(node):
                order.append(node)
            if self.types.get(node) == "userTask":
                continue
            queue.extend(self.forward.get(node, []))
        return order

    def immediate_gateways(self, task: str) -> list[str]:
        """The first decision gateway on each path out of task (through no user task)."""
        found, seen = [], {task}
        queue = deque(self.forward.get(task, []))
        while queue:
            node = queue.popleft()
            if node in seen:
                continue
            seen.add(node)
            if self.is_decision(node):
                found.append(node)
                continue
            if self.types.get(node) == "userTask":
                continue
            queue.extend(self.forward.get(node, []))
        return found

    def inspection_timer(self, task: str) -> str | None:
        """The interrupting timer boundary event on the task, the 48-hour one when there are
        several."""
        timers = []
        for identity, element in self.elements.items():
            if self.types[identity] != "boundaryEvent" or element.get("attachedToRef") != task:
                continue
            if element.get("cancelActivity", "true").strip().lower() == "false":
                continue
            if any(local(c.tag) == "timerEventDefinition" for c in element):
                timers.append((0 if self.timer_seconds(identity) == 48 * 3600 else 1, identity))
        return sorted(timers)[0][1] if timers else None

    def timer_seconds(self, boundary: str) -> float | None:
        """The duration of a boundary event's timeDuration in seconds: an ISO 8601 duration
        (PT48H, P2D, PT2880M, ...), also as a quoted literal in ${...}; None otherwise."""
        element = self.elements.get(boundary)
        if element is None:
            return None
        for definition in element:
            if local(definition.tag) != "timerEventDefinition":
                continue
            for child in definition:
                if local(child.tag) != "timeDuration":
                    continue
                text = "".join(child.itertext()).strip()
                literal = re.fullmatch(r"[$#]\{\s*(['\"])(.*)\1\s*\}", text, re.S)
                return iso_duration_seconds(literal.group(2) if literal else text)
        return None


# ---- discovery ----------------------------------------------------------------------------
def _distance_from_start(model: Model) -> dict[str, int]:
    dist = {"startEvent": 0}
    queue = deque(["startEvent"])
    while queue:
        node = queue.popleft()
        for nxt in model.forward.get(node, []):
            if nxt not in dist:
                dist[nxt] = dist[node] + 1
                queue.append(nxt)
    return dist


def discover(model: Model, fields: dict[str, set[str]]) -> dict:
    dist = _distance_from_start(model)

    every = {task: {g for g, names in fields.items()
                    if ({var_key(p.id) for p in model.writable(task)} | {var_key(p.binding) for p in model.writable(task) if p.binding})
                    & {var_key(n) for n in names}} for task in model.user_tasks}

    def performers(group: str) -> list[str]:
        """Tasks taking the group, the most specific first (an initializer task declaring every
        field takes them all), then nearest the start."""
        found = [task for task, groups in every.items() if group in groups]
        return sorted(found, key=lambda t: (len(every[t]), dist.get(t, 10**6), t))

    def deciders(group: str) -> list[str]:
        """The tasks that perform the group's decision, as the replay counts them: those taking
        its fields and the fewest other groups (an initializer is not a decision), nearest the
        start first."""
        found = [task for task in performers(group) if group != 'quality_waiver_outcome' or model.takes_waiver(task)]
        fewest = min((len(every[t]) for t in found), default=0)
        return [t for t in found if len(every[t]) == fewest]

    def output_vars(task: str | None, group: str) -> set[str]:
        """Every name the task's properties that take the group's fields are stored under."""
        if not task:
            return set()
        names = {var_key(n) for n in fields.get(group, set())}
        return {n for p in model.writable(task) if var_key(p.id) in names or var_key(p.binding or "") in names
                for n in p.names}

    def gateway_reading(task: str | None, variables: set[str]) -> str | None:
        """The first decision gateway after task (through no other user task) whose conditions
        read one of the variables (compared by key: in_/out_, case and separators ignored, as
        v1.1 matched out_x to x); else the first gateway right after the task."""
        if not task:
            return None
        keys = {var_key(v) for v in variables}
        for gateway in model.next_gateways(task):
            if keys and {var_key(v) for v in model.condition_variables(gateway)} & keys:
                return gateway
        immediate = model.immediate_gateways(task)
        return immediate[0] if immediate else None

    d: dict = {}
    for role, group in [
        ("procurement_task", "procurement_check_outcome"), ("sourcing_task", "sourcing_attempt_outcome"),
        ("quality_inspection_task", "quality_inspection_outcome"), ("expedited_quality_task", "expedited_quality_outcome"),
        ("cost_variance_task", "cost_variance_review_outcome"), ("executive_cost_task", "executive_cost_escalation_outcome"),
        ("mix_precheck_task", "mix_feasibility_outcome"), ("sc_director_review_task", "sc_director_review_outcome"),
        ("sales_confirmation_task", "channel_review_outcome"), ("executive_waiver_task", "executive_waiver_outcome"),
    ]:
        found = performers(group)
        d[role] = found[0] if found else None
    d["quality_waiver_tasks"] = deciders("quality_waiver_outcome")
    d["quality_waiver_task"] = d["quality_waiver_tasks"][0] if d["quality_waiver_tasks"] else None
    escalation = performers("escalation_outcome")
    if not escalation:
        escalation = [t for t in model.user_tasks if model.has_role(t, "executive") and _terminal(model, t)]
    d["escalation_task"] = escalation[0] if escalation else None
    d["escalation_end"] = None
    if d["escalation_task"]:
        ends = [n for n in model.reach(d["escalation_task"], through_tasks=False)
                if model.types.get(n) == "endEvent" and n != MAIN_END]
        d["escalation_end"] = sorted(ends)[0] if ends else None
    capacity_vars = output_vars(CAPACITY, "plan_assessment_outcome")
    d["capacity_assessment_vars"] = sorted(capacity_vars)
    # mix adjustment: the user task right before the pre-validation
    mix = None
    if d["mix_precheck_task"]:
        before = [t for t in model.user_tasks if t != d["mix_precheck_task"]
                  and d["mix_precheck_task"] in model.reach(t, through_tasks=False)]
        before.sort(key=lambda t: (not model.has_role(t, "scdirector"), dist.get(t, 10**6), t))
        mix = before[0] if before else None
    d["mix_adjustment_task"] = mix
    waivers = set(d["quality_waiver_tasks"])
    restriction = [task for task in model.user_tasks if restriction_properties(model, task)]
    restriction.sort(key=lambda task: (not model.authorized(task, 'qa'),
        not any(model.reachable(waiver, task) for waiver in waivers), dist.get(task, 10**6), task))
    d['restriction_producers'] = restriction
    d["material_restriction_task"] = restriction[0] if restriction else None
    d['material_restriction_vars'] = sorted({name for task in restriction
        for prop in restriction_properties(model, task) for name in prop.names})
    # gateways deciding on each output
    d["risk_gateway"] = gateway_reading(d["procurement_task"], output_vars(d["procurement_task"], "procurement_check_outcome"))
    src_vars = output_vars(d["sourcing_task"], "sourcing_attempt_outcome")
    # the cost output: the sourcing property named for cost (by id or binding), under every
    # name it is stored as (a binding without "cost" included)
    cost_vars = {n for p in model.writable(d["sourcing_task"])
                 if "cost" in var_key(p.id) or "cost" in var_key(p.binding or "")
                 for n in p.names} if d["sourcing_task"] else set()
    d["cost_variance_vars"] = sorted(cost_vars)
    d["sourcing_gateway"] = gateway_reading(d["sourcing_task"], src_vars - cost_vars) or gateway_reading(d["sourcing_task"], src_vars)
    d["cost_variance_gateway"] = None
    cost_keys = {var_key(c) for c in cost_vars}
    if cost_vars:
        for gateway in sorted(model.types, key=lambda g: (dist.get(g, 10**6), g)):
            if model.is_decision(gateway) and {var_key(c) for c in model.condition_variables(gateway)} & cost_keys \
                    and d["sourcing_task"] and model.reachable(d["sourcing_task"], gateway):
                if d["cost_variance_task"] and not model.reachable(gateway, d["cost_variance_task"]):
                    continue
                d["cost_variance_gateway"] = gateway
                break
    d["quality_grade_gateway"] = gateway_reading(d["quality_inspection_task"], output_vars(d["quality_inspection_task"], "quality_inspection_outcome"))
    d["waiver_decision_gateway"] = None
    for waiver in d["quality_waiver_tasks"][::-1]:
        d["waiver_decision_gateway"] = gateway_reading(waiver, output_vars(waiver, "quality_waiver_outcome"))
        if d["waiver_decision_gateway"]:
            break
    d["expedited_gateway"] = gateway_reading(d["expedited_quality_task"], output_vars(d["expedited_quality_task"], "expedited_quality_outcome"))
    d["capacity_verdict_gateway"] = gateway_reading(CAPACITY, capacity_vars) if capacity_vars else (
        next(iter(model.next_gateways(CAPACITY)), None) if CAPACITY in model.elements else None)
    d["mix_validation_vars"] = sorted(output_vars(d["mix_precheck_task"], "mix_feasibility_outcome"))
    d["mix_validation_gateway"] = gateway_reading(d["mix_precheck_task"], set(d["mix_validation_vars"]))
    review_vars = output_vars(d["sc_director_review_task"], "sc_director_review_outcome") | output_vars(
        d["sales_confirmation_task"], "channel_review_outcome")
    d["review_vars"] = sorted(review_vars)
    # parallel review split and join
    d["approval_split"] = d["approval_join"] = None
    sc, sales = d["sc_director_review_task"], d["sales_confirmation_task"]
    if sc and sales:
        for gateway in sorted(i for i, t in model.types.items() if t == "parallelGateway" and i not in ORIGINAL_ELEMENTS):
            near = model.reach(gateway, through_tasks=False)
            if sc in near and sales in near and not d["approval_split"]:
                d["approval_split"] = gateway
            if gateway in model.reach(sc, through_tasks=False) and gateway in model.reach(sales, through_tasks=False) \
                    and not d["approval_join"]:
                d["approval_join"] = gateway
    after_reviews = d["approval_join"] or sales or sc
    d["sales_gateway"] = gateway_reading(after_reviews, review_vars) if after_reviews else None
    d["timer_boundary_event"] = model.inspection_timer(d["quality_inspection_task"]) if d["quality_inspection_task"] else None
    # inclusive merge into the mix adjustment
    d["inclusive_merge"] = None
    if mix:
        for gateway in sorted(i for i, t in model.types.items() if t == "inclusiveGateway"):
            if len(model.incoming(gateway)) >= 2 and mix in model.reach(gateway, through_tasks=False):
                d["inclusive_merge"] = gateway
                break
    # loop guards: decision gateways between the pre-validation and the next user task
    d["loop_guards"] = []
    if d["mix_precheck_task"]:
        d["loop_guards"] = sorted(n for n in model.reach(d["mix_precheck_task"], through_tasks=False) if model.is_decision(n))
    return d


def _terminal(model: Model, task: str) -> bool:
    reach = model.reach(task)
    return MAIN_END not in reach and any(model.types.get(n) == "endEvent" for n in reach)


# ---- producers ---------------------------------------------------------------------------
def producers(model: Model) -> dict[str, set[str]]:
    """variable -> user tasks whose writable form properties store it: under every name the
    replay stores a completion's value (binding, id, id without in_/out_)."""
    out: dict[str, set[str]] = {}
    for task in model.user_tasks:
        for prop in model.writable(task):
            for name in prop.names:
                out.setdefault(name, set()).add(task)
    return out


def start_values(model: Model) -> set[str]:
    names = set(model.role_variables())
    for prop in model.start_value_properties():
        names |= {prop.id, re.sub(r"^in_", "", prop.id), prop.binding or ""}
    return names - {""}


def variable_produced(model: Model, variable: str, consumer: str, made: dict[str, set[str]],
                      expression_set: set[str], starts: set[str]) -> bool:
    """A variable is produced when the model sets it (execution.setVariable), it is a start
    value, or an upstream user task's writable property stores it, compared by key (v1.1
    accepted out_x, x and camelCase for one another)."""
    key = var_key(variable)
    if key in {var_key(v) for v in expression_set} or key in {var_key(v) for v in starts}:
        return True
    tasks = set().union(*(t for v, t in made.items() if var_key(v) == key)) if made else set()
    return any(model.reachable(task, consumer) for task in tasks)


def replay_ran(replay: dict | None, scenario: str, group: str):
    """Whether a task taking `group` completed in the scenario's replayed run, or None when the
    run did not finish."""
    rows = {row["scenario_id"]: row for row in (replay or {}).get("scenarios", [])}
    row = rows.get(scenario)
    if not row or row.get("failure") or "completed" not in row:
        return None
    owners = set((replay or {}).get("performers", {}).get(group, []))
    return any(count for task, count in row["completed"].items() if task in owners)


# ---- Section A ---------------------------------------------------------------------------
def check_structural(model: Model, d: dict, replay: dict | None) -> dict:
    r = {}
    runs = {row["scenario_id"]: row for row in (replay or {}).get("scenarios", [])}
    proc, src, qi = d["procurement_task"], d["sourcing_task"], d["quality_inspection_task"]
    mix, pre = d["mix_adjustment_task"], d["mix_precheck_task"]
    sc, sales = d["sc_director_review_task"], d["sales_confirmation_task"]
    r["check_1_bpmn_parseable"] = True
    r["check_2_direct_link_broken"] = not any(
        s == "task_skuSequencing" and t == CAPACITY for s, t, _ in model.flows.values())
    r["check_3_procurement_task_inserted"] = bool(proc) and model.reachable("startEvent", proc) \
        and model.reachable(proc, CAPACITY)
    risk = d["risk_gateway"]
    risk_flows = model.outgoing(risk) if risk else []
    r["check_4_risk_gateway_2_flows"] = len(risk_flows) >= 2 and any(c for _, _, c in risk_flows)
    r["check_5_no_risk_path_to_main_flow"] = any(
        t == CAPACITY or CAPACITY in model.reach(t, blocked={src} if src else set()) for _, t, _ in risk_flows)
    r["check_6_exception_path_sourcing"] = bool(src) and any(
        t == src or src in model.reach(t) for _, t, _ in risk_flows)
    sg = d["sourcing_gateway"]
    sg_flows = model.outgoing(sg) if sg else []
    r["check_7_sourcing_gateway_branches"] = len(sg_flows) >= 2 and any(c for _, _, c in sg_flows) and any(
        t == CAPACITY or CAPACITY in model.reach(t) for _, t, _ in sg_flows)
    ag = d["sales_gateway"]
    r["check_8_closed_loop_back_routing"] = bool(ag) and any(
        t == CAPACITY or CAPACITY in model.reach(t, blocked={PLAN}) for _, t, _ in model.outgoing(ag))
    others = [e for e in model.end_events if e != MAIN_END]
    r["check_9_escalation_terminal_path"] = bool(others) and any(
        model.has_role(t, "executive") and _terminal(model, t) for t in model.user_tasks)
    cv = d["capacity_verdict_gateway"]
    cv_flows = model.outgoing(cv) if cv else []
    escalations = {t for t in model.user_tasks if model.has_role(t, "executive")}
    r["check_10_capacity_verdict_gateway"] = (
        not any(s == CAPACITY and t == PLAN for s, t, _ in model.flows.values())
        and len(cv_flows) >= 2
        and any(t == PLAN or PLAN in model.reach(t, through_tasks=False) for _, t, _ in cv_flows)
        and any((mix and (t == mix or mix in model.reach(t, through_tasks=False)))
                or (t in escalations or model.reach(t, through_tasks=False) & escalations) for _, t, _ in cv_flows)
    )
    vg = d["mix_validation_gateway"]
    r["check_11_mix_prevalidation_loop"] = bool(mix and pre and vg) and any(
        t == mix or mix in model.reach(t, through_tasks=False) for _, t, _ in model.outgoing(vg)) and any(
        (sc and sc in model.reach(t, through_tasks=False, blocked={mix})) or (sales and sales in model.reach(t, through_tasks=False, blocked={mix}))
        or t in {sc, sales} for _, t, _ in model.outgoing(vg))
    r["check_12_inclusive_gateway_merge"] = bool(d["inclusive_merge"])
    split, join = d["approval_split"], d["approval_join"]
    parallel_pair = bool(split and join) and model.has_role(sc, "scdirector") and model.has_role(sales, "salesdirector")
    multi = False
    if pre:
        for task in model.reach(pre):
            element = model.elements.get(task)
            if model.types.get(task) == "userTask" and element is not None:
                for child in element:
                    if local(child.tag) == "multiInstanceLoopCharacteristics" and \
                            child.get("isSequential", "false").lower() == "false":
                        multi = True
    r["check_13_parallel_approval"] = parallel_pair or multi
    state_vars = set()
    if cv:
        state_vars |= model.condition_variables(cv)
        for _, t, _ in cv_flows:
            for g in [t] if model.is_decision(t) else []:
                state_vars |= model.condition_variables(g)
                for _, t2, _ in model.outgoing(g):
                    if model.is_decision(t2):
                        state_vars |= model.condition_variables(t2)
    r["check_14_state_dependent_routing"] = len(state_vars) >= 2
    r["original_elements_preserved"] = ANCHORS.items() <= model.types.items()
    r["role_assignments_correct"] = bool(mix and sales) and model.has_role(mix, "scdirector") and \
        model.has_role(sales, "salesdirector")
    r["check_15_quality_inspection_inserted"] = bool(qi) and model.reachable(qi, CAPACITY) and (
        not proc or model.reachable(proc, qi)) and (not src or model.reachable(src, qi))
    gg = d["quality_grade_gateway"]
    gg_flows = model.outgoing(gg) if gg else []
    r["check_16_quality_grade_gateway"] = len(gg_flows) >= 2 and any(c for _, _, c in gg_flows)
    waivers = d["quality_waiver_tasks"]
    # A17 also needs the joint sign-off to work: S39 passes, its veto runs included (either
    # signer's rejection stops the material), so two sign-off tasks writing one decision fail.
    r["check_17_grade_b_waiver_approval"] = bool(waivers and gg) and all(model.reachable(gg, w) for w in waivers) \
        and model.joint_signoff(set(waivers)) and bool(runs.get("S39", {}).get("pass"))
    r["check_18_grade_c_to_inclusive_merge"] = bool(d["inclusive_merge"]) and replay_ran(
        replay, "S43", "mix_feasibility_outcome") is True
    timer = d["timer_boundary_event"]
    r["check_19_timer_boundary_event"] = bool(timer) and model.timer_seconds(timer) == 48 * 3600
    exp = d["expedited_quality_task"]
    r["check_20_timer_to_expedited_decision"] = bool(timer and exp) and model.reachable(timer, exp)
    cg, fin = d["cost_variance_gateway"], d["cost_variance_task"]
    cg_flows = model.outgoing(cg) if cg else []
    r["check_21_cost_variance_gateway"] = bool(cg and fin) and len(cg_flows) >= 2 and any(
        t == fin or fin in model.reach(t, through_tasks=False) for _, t, _ in cg_flows) and any(
        t != fin and fin not in model.reach(t, through_tasks=False) for _, t, _ in cg_flows)
    r['check_21_cost_variance_gateway'] &= {15, 25} <= set().union(*(
        _cost_thresholds(model, node, set(d['cost_variance_vars'])) for node in model.elements
        if model.is_decision(node)))
    mr = d["material_restriction_task"]
    r["check_22_material_restriction_doc"] = bool(mr) and model.reachable(mr, CAPACITY) and any(
        w == mr or model.reachable(w, mr) for w in waivers)
    sc_keys = {var_key(n) for p in model.writable(sc) for n in p.names} if sc else set()
    sales_keys = {var_key(n) for p in model.writable(sales) for n in p.names} if sales else set()
    chain = model.next_gateways(d['approval_join']) if d['approval_join'] else []
    ag_keys = {var_key(variable) for gateway in chain for variable in model.condition_variables(gateway)}
    r["check_25_parallel_var_production"] = bool(ag_keys & sc_keys and ag_keys & sales_keys) and (
        replay is None or all(runs.get(case, {}).get('checks', {}).get('director_veto') for case in ('S31', 'S32')))
    # the loop counter: a variable a loop guard reads that the model maintains with
    # setVariable (a form may declare it too), other than the pre-validation's verdict
    validation_keys = {var_key(n) for n in d["mix_validation_vars"]}
    set_keys = {var_key(v) for v in set_variables(model.all_expression_text())}
    counters = set()
    for gateway in d["loop_guards"]:
        counters |= {v for v in model.condition_variables(gateway)
                     if var_key(v) not in validation_keys and var_key(v) in set_keys}
    s57 = runs.get("S57", {})
    r["check_27_loop_counter_variable"] = bool(counters) and bool(s57.get("pass"))
    r["check_28_loop_escalation_on_max"] = bool(mix) and any(
        any(e != MAIN_END and e in model.reach(t, blocked={mix} | ({sc, sales} - {None}))
            for e in model.end_events)
        for gateway in d["loop_guards"] for _, t, _ in model.outgoing(gateway))
    lanes = set()
    if mix:
        inputs = {var_key(p.binding) if p.binding else var_key(p.id)
                  for p in model.properties(mix) if not p.writable or p.id.startswith("in_")}
        for task in model.user_tasks:
            if task == mix or not model.reachable(task, mix):
                continue
            if inputs & {var_key(p.variable) for p in model.writable(task)} | (
                    inputs & {var_key(p.id) for p in model.writable(task)}):
                lanes.add(_lane_or_role(model, task))
    def linked(task, field):
        return bool(task and mix and model.reachable(task, mix)) and any(
            var_key(field) in {var_key(name) for name in prop.names}
            and model.inputs(mix).intersection(prop.stored_names) for prop in model.writable(task))

    r["check_29_cross_lane_dependency"] = len(lanes) >= 2 and linked(qi, 'material_grade') and all(
        linked(src, field) for field in ('resolution_status', 'cost_variance_pct'))
    r["check_31_temporal_constraint"] = bool(timer and exp) and _within_two(model, timer, exp)
    r["check_process_definition_key"] = model.process_key == MODIFIED_PROCESS_KEY
    return r


def _lane_or_role(model: Model, task: str) -> str:
    lane = model.lane_of(task)
    if lane:
        return "lane:" + var_key(lane)
    for role in ("qa", "procurement", "finance", "scdirector", "salesdirector", "supplychainlead", "executive"):
        if model.has_role(task, role):
            return "role:" + role
    return "task:" + task


def _within_two(model: Model, source: str, target: str) -> bool:
    frontier = [source]
    for _ in range(2):
        nxt = []
        for node in frontier:
            for succ in model.forward.get(node, []):
                if succ == target:
                    return True
                if model.types.get(succ) != "userTask":
                    nxt.append(succ)
        frontier = nxt
    return False


# ---- Section D ---------------------------------------------------------------------------
def check_anti_gaming(model: Model, d: dict, replay: dict | None) -> dict:
    r = {}
    conditions = [c for _, _, c in model.flows.values() if c]
    hardcoded = any(c.strip() in ("true", "false", "1", "0") for c in conditions)
    r["conditions_use_variables"] = bool(conditions) and all(
        re.fullmatch(r"[$#]\{.+\}", c.strip(), re.S) for c in conditions) and not hardcoded
    r["no_hardcoded_conditions"] = not hardcoded
    r["min_conditions_met"] = len(conditions) >= 3
    r["original_elements_preserved"] = ANCHORS.items() <= model.types.items()
    exclusive = [g for g, t in model.types.items() if t == "exclusiveGateway" and g not in ORIGINAL_ELEMENTS
                 and len(model.outgoing(g)) >= 2]
    ok = 0
    for g in exclusive:
        default = model.elements[g].get("default", "")
        if default in model.flows and model.flows[default][0] == g and not model.flows[default][2]:
            ok += 1
    r["default_flows_on_gateways"] = ok == len(exclusive)
    new_tasks = [t for t in model.user_tasks if t not in ORIGINAL_ELEMENTS]
    r["new_tasks_have_documentation"] = all(len(model.documentation(t).strip()) > 10 for t in new_tasks)
    timers = [d["timer_boundary_event"]] if d["timer_boundary_event"] else [
        i for i, t in model.types.items() if t == "boundaryEvent"]
    d8 = False
    for timer in timers:
        for definition in model.elements[timer]:
            if local(definition.tag) != "timerEventDefinition":
                continue
            for child in definition:
                text = "".join(child.itertext()).strip()
                if local(child.tag) == "timeDuration" and (text.startswith("P") or text.startswith("${")):
                    d8 = True
                if local(child.tag) in {"timeDate", "timeCycle"} and text:
                    d8 = True
    r["d8_timer_has_proper_expression"] = d8
    r["d9_cost_variance_uses_variable"] = bool(d["cost_variance_gateway"])
    r["d10_quality_grade_uses_variable"] = bool(d["quality_grade_gateway"])
    divergence = 0
    for low, high, group in [("S01", "S05", "sourcing_attempt_outcome"),
                             ("S05", "S38", "quality_waiver_outcome"),
                             ("S50", "S49", "cost_variance_review_outcome")]:
        a, b = replay_ran(replay, low, group), replay_ran(replay, high, group)
        if a is False and b is True:
            divergence += 1
    r["d13_path_sensitivity_analysis"] = divergence >= 2
    made = producers(model)
    expression_set = set_variables(model.all_expression_text())
    starts = start_values(model)
    issues = []
    for gateway in [g for g in model.types if model.is_decision(g) and g not in ORIGINAL_ELEMENTS]:
        for variable in model.condition_variables(gateway):
            if not variable_produced(model, variable, gateway, made, expression_set, starts):
                issues.append((gateway, variable))
    r["d14_conditions_use_upstream_outputs"] = not issues
    tautologies = {"${true}", "${1==1}", "${1 == 1}", "${!false}", "true", "1==1", "1 == 1"}
    r["d11_no_constant_only_routing"] = not any(
        (conds := [c for _, _, c in model.outgoing(g) if c]) and all(c.strip().lower() in tautologies for c in conds)
        for g in model.types if model.is_decision(g) and g not in ORIGINAL_ELEMENTS)
    r["d12_gateway_3way_exists"] = any(
        len(model.outgoing(g)) >= 3 for g in model.types if model.is_decision(g) and g not in ORIGINAL_ELEMENTS)
    from_start = model.reach("startEvent", include_start=True)
    to_end = set()
    queue = deque(model.end_events)
    while queue:
        node = queue.popleft()
        if node in to_end:
            continue
        to_end.add(node)
        queue.extend(model.reverse.get(node, []))
    r["d15_no_dead_branches"] = all(n in from_start and n in to_end for n in model.elements if n not in ORIGINAL_ELEMENTS)
    r["d16_new_branches_reach_end"] = all(
        t in to_end for g in model.types if model.is_decision(g) and g not in ORIGINAL_ELEMENTS
        for _, t, _ in model.outgoing(g))
    return r


# ---- Section E ---------------------------------------------------------------------------
def shares(model: Model, task: str) -> list[Prop]:
    return [prop for prop in model.writable(task) if any(
        re.search('share|pct|percent', var_key(name)) for name in prop.names) and not any(
        re.search('total|cost|variance|volumeadjustment', var_key(name)) for name in prop.names)]


def numeric_proposal(model: Model, task: str) -> bool:
    outputs = shares(model, task)
    return len(outputs) >= 2 and len({prop.variable for prop in outputs}) == len(outputs) and all(
        prop.type in {'long', 'double'} for prop in outputs)


def original_forms(model: Model) -> bool:
    for task, expected in ORIGINAL_FORM_PROPERTIES.items():
        props = {prop.id: prop for prop in model.properties(task)}
        if model.types.get(task) != 'userTask' or not expected <= props.keys():
            return False
        for name in expected:
            prop = props[name]
            if (prop.type != ORIGINAL_TYPES.get(name, 'string') or not prop.readable
                    or prop.writable != name.startswith('out_')
                    or prop.required != (name not in OPTIONAL_PROPERTIES.get(task, set()))):
                return False
            if prop.type == 'enum' and ('CONFIRMED' not in prop.choices or (
                    name == 'out_overall_verdict' and 'NEEDS_ADJUSTMENT' not in prop.choices)):
                return False
    return True


def restriction_properties(model: Model, task: str) -> list[Prop]:
    return [prop for prop in model.writable(task) if prop.type == 'string' and
            any('restriction' in var_key(name) for name in prop.names)]


def check_data_flow(model: Model, d: dict) -> dict:
    r = {}
    r["e1_original_form_properties_preserved"] = original_forms(model)
    e2 = True
    for role in ("procurement_task", "sourcing_task", "mix_adjustment_task", "sales_confirmation_task"):
        task = d.get(role)
        if not task:
            continue
        ids = [p.id for p in model.properties(task)]
        e2 &= any(i.startswith("in_") for i in ids) and any(i.startswith("out_") for i in ids)
    r["e2_new_tasks_have_io_properties"] = e2 and numeric_proposal(model, d['mix_adjustment_task'])
    made = producers(model)
    made_keys: dict[str, set[str]] = {}
    for variable, tasks in made.items():
        made_keys.setdefault(var_key(variable), set()).update(tasks)
    expression_set = {var_key(v) for v in set_variables(model.all_expression_text())}
    broken = []
    for task in model.user_tasks:
        if task == "task_salesDemand":
            continue
        for prop in model.properties(task):
            if not prop.id.startswith("in_"):
                continue
            if prop.default is not None and not prop.writable:
                continue
            key = var_key(prop.binding) if prop.binding else var_key(prop.id)
            if key in expression_set:
                continue
            sources = made_keys.get(key, set()) - {task}
            if not any(model.reachable(source, task) for source in sources):
                broken.append((task, prop.id))
    r["e3_producer_consumer_chains_intact"] = not broken
    starts = start_values(model)
    expression_vars = set_variables(model.all_expression_text())
    r["e4_gateway_variables_have_producers"] = all(
        variable_produced(model, v, g, made, expression_vars, starts)
        for g in model.types if model.is_decision(g) for v in model.condition_variables(g))
    r["e5_quality_produces_grade"] = bool(d["quality_inspection_task"])
    mix = d["mix_adjustment_task"]
    r['e6_restriction_reaches_both_consumers'] = bool(mix) and any(
        all(model.reachable(producer, task) and model.inputs(task).intersection(prop.stored_names)
            for task in (mix, 'task_procurementExecution')) for producer in d['restriction_producers']
        for prop in restriction_properties(model, producer))
    r["e7_cost_variance_data_chain"] = bool(d["cost_variance_vars"]) and bool(d["cost_variance_gateway"])
    return r


# ---- Section F ---------------------------------------------------------------------------
LANE_ROLES = {
    "directors": ("supplychaindirector", "supplychainmgmt", "salesdirector", "salesmgmt"),
    "sales": ("saleslead", "sales", "salesdirector", "salesmgmt"),
    "production": ("productionlead", "production"),
    "plant": ("productionlead", "production"),
    "factory": ("productionlead", "production"),
    "procurement": ("procurementlead", "procurement"),
    "supplychain": ("supplychainlead", "supplychain", "supplychaindirector", "supplychainmgmt"),
    "supplychaindirector": ("supplychaindirector", "supplychainmgmt"),
    "quality": AUTHORITY['qa'],
    "finance": ("financecontroller", "finance", "financemgmt"),
    "executive": AUTHORITY['executive'],
    "escalation": ("executive",),
    "logistics": ("logisticscoordinator", "logistics"),
}


def check_role_coupling(model: Model, d: dict) -> dict:
    r = {}
    r["f1_original_assignees_preserved"] = all(
        model.attr(task, "assignee") == assignee and model.attr(task, 'candidateGroups').strip() == group
        and model.role_tags(task) <= {var_key(assignee), group}
        for task, (assignee, group) in ORIGINAL_ROLE_ASSIGNMENTS.items())
    required = {'procurement_task': 'procurement', 'sourcing_task': 'procurement',
                'mix_adjustment_task': 'scdirector', 'sc_director_review_task': 'scdirector',
                'sales_confirmation_task': 'salesdirector', 'expedited_quality_task': 'supplychainlead',
                'executive_cost_task': 'executive', 'executive_waiver_task': 'executive',
                'escalation_task': 'executive'}
    r['f2_new_task_roles_correct'] = (model.joint_signoff(set(d['quality_waiver_tasks']))
                                     and all(model.authorized(d[key], role) for key, role in required.items()))
    level = 0
    monotonic = True
    for role in ("procurement_task", "sourcing_task", "mix_adjustment_task", "sales_confirmation_task", "escalation_task"):
        task = d.get(role)
        if not task:
            continue
        current = LEVELS[model.level(task)]
        if current < level:
            monotonic = False
        level = max(level, current)
    r["f3_authority_escalation_monotonic"] = monotonic
    f4 = True
    for task in model.user_tasks:
        lane = model.lane_of(task)
        if not lane:
            continue
        name = var_key(lane)
        allowed = set()
        for keyword, roles in LANE_ROLES.items():
            if keyword in name:
                allowed |= set(roles)
        if not allowed:
            continue
        tags = model.role_tags(task)
        if not tags or not tags <= allowed:
            f4 = False
    r["f4_lane_task_consistency"] = f4
    r['f5_all_new_tasks_have_role'] = all(model.role_tags(task) for task in model.user_tasks if task not in ANCHORS)
    qa_tasks = [d["quality_inspection_task"], d["material_restriction_task"]]
    r["f6_quality_tasks_qa_assigned"] = all(model.authorized(task, 'qa') for task in qa_tasks)
    r["f7_finance_controller_assigned"] = model.authorized(d['cost_variance_task'], 'finance')
    return r


# ---- Section C ---------------------------------------------------------------------------
# A key cites element IDs when its last word names elements ("node", "after_gateway", "flowId",
# "boundary_event") and no word says it holds something else ("node_type", "removed_flow");
# "timer_duration": "PT48H" is a duration, not a citation.
ELEMENT_WORDS = {"node", "nodes", "task", "tasks", "gateway", "gateways", "event", "events", "flow", "flows",
                 "element", "elements", "after", "before", "source", "target", "boundary", "merge", "split",
                 "join", "timer", "end", "start", "id", "ids", "sequence", "ref", "refs", "producer", "consumer"}
NOT_ELEMENT_WORDS = {"type", "types", "role", "roles", "assigned", "assignee", "assignees", "group", "groups",
                     "variable", "variables", "condition", "conditions", "description", "name", "names",
                     "rationale", "output", "outputs", "input", "inputs", "property", "properties", "removed",
                     "deleted", "replaced", "former", "original", "old", "text", "how", "note", "notes",
                     "threshold", "thresholds", "value", "values", "key", "keys", "expression", "candidate",
                     "duration", "date", "cycle", "definition", "listener"}
ID_LIKE = re.compile(r"[A-Za-z_][\w\-.]*")


def _element_key(key: str) -> bool:
    words = [w.lower() for w in re.split(r"[_\W]+|(?<=[a-z0-9])(?=[A-Z])", key) if w]
    return bool(words) and words[-1] in ELEMENT_WORDS and not (set(words) & NOT_ELEMENT_WORDS)


def read_json(path: Path):
    """Parsed JSON (UTF-8, with or without BOM), or None."""
    try:
        return json.loads(path.read_bytes().decode("utf-8-sig"))
    except (OSError, UnicodeDecodeError, ValueError):
        return None


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)


def _json_numbers(value):
    """Numeric JSON values (booleans excluded)."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if math.isfinite(value):
            yield float(value)
    elif isinstance(value, list):
        for item in value:
            yield from _json_numbers(item)
    elif isinstance(value, dict):
        for item in value.values():
            yield from _json_numbers(item)


def _cited(value, key: str = ""):
    """(key, id) pairs for ID-like values under keys that name elements (node, gateway, flow,
    after, before, ...; not type, role, variable, condition, removed, original, duration, ...)."""
    if isinstance(value, dict):
        for k, v in value.items():
            yield from _cited(v, str(k))
    elif isinstance(value, list):
        for item in value:
            yield from _cited(item, key)
    elif isinstance(value, str) and key and _element_key(key) and ID_LIKE.fullmatch(value.strip()) \
            and iso_duration_seconds(value) is None:
        yield key, value.strip()


def description(entry, keys):
    if not isinstance(entry, dict):
        return ''
    return ' '.join(text for key in keys for text in _strings(entry.get(key))).strip()


def expression_key(text):
    body = text.strip().removeprefix('${').removeprefix('#{').removesuffix('}')
    operators = dict(eq='==', ne='!=', gt='>', ge='>=', lt='<', le='<=', **{'and': '&&', 'or': '||'})
    tokens = re.findall(r'''"[^"]*"|'[^']*'|\w+|[^\s]''', body)
    body = ''.join(operators.get(token, token.replace('"', "'")) for token in tokens)
    reversed_ops = {'>': '<', '>=': '<=', '<': '>', '<=': '>=', '==': '==', '!=': '!='}
    return re.sub(r"(?<![\w.])(\d+(?:\.\d+)?|'[^']*')([<>]=?|==|!=)([a-zA-Z_]\w*)(?=$|[)&|])",
                  lambda match: match[3] + reversed_ops[match[2]] + match[1], body)


def claimed_conditions(model, entry, direct, scope):
    """Conditions on cited edges, or on the cited gateway when only context/default
    edges are given. Explicit flow claims remain bound to their cited edges."""
    conditions = {flow: condition for flow, (source, _, condition) in model.flows.items()
                  if condition and source in model.elements
                  and model.elements[source].get('default') != flow}
    local_flows = direct & model.flows.keys()
    conditional_flows = local_flows & conditions.keys()
    gateways = {node for node in direct if model.is_decision(node)}
    explicit_flows = {identity for key, value in entry.items()
                      if re.sub('ids?$', '', var_key(key)) in ('flow', 'flows', 'sequenceflow', 'sequenceflows')
                      for _, identity in _cited(value, key)} & local_flows
    if explicit_flows:
        selected = explicit_flows
    elif conditional_flows:
        selected = conditional_flows
    elif gateways:
        selected = {flow for flow, (source, _, _) in model.flows.items() if source in gateways}
    elif local_flows:
        selected = local_flows
    else:
        selected = {flow for flow, (source, _, _) in model.flows.items() if source in scope or flow in scope}
    return [conditions[flow] for flow in selected if flow in conditions]


def claim_matches(model, entry, scope):
    if isinstance(entry, list):
        return all(claim_matches(model, item, scope) for item in entry)
    if not isinstance(entry, dict):
        return True
    direct = {identity for key, value in entry.items()
              for item in (value if isinstance(value, list) else [value]) if isinstance(item, str)
              for _, identity in _cited(item, key)}
    scope = scope | direct
    source = entry.get('producer', entry.get('source'))
    target = entry.get('consumer', entry.get('target'))
    if isinstance(source, str) and isinstance(target, str) and 'variable' in entry:
        name = entry['variable']
        if not isinstance(name, str) or not model.reachable(source, target) or not any(
                var_key(name) in {var_key(alias) for alias in prop.names}
                and model.inputs(target).intersection(prop.stored_names) for prop in model.writable(source)):
            return False
    focus = {name for obj in (entry, entry.get('elements')) if isinstance(obj, dict)
             for key in ('node', 'nodes', 'task', 'tasks', 'element', 'element_id') for name in _strings(obj.get(key))}
    tasks = (focus & set(model.user_tasks)) or (scope & set(model.user_tasks))
    for key, value in entry.items():
        if isinstance(value, (dict, list)) and not claim_matches(model, value, scope):
            return False
        kind = var_key(key)
        strings = [value] if isinstance(value, str) else value if isinstance(value, list) else []
        for text in (item.strip() for item in strings if isinstance(item, str)):
            if text and kind in ('assignedto', 'assignee', 'role', 'candidategroup', 'candidategroups', 'candidateusers'):
                attribute = {'assignee': 'assignee', 'candidategroup': 'candidateGroups',
                             'candidategroups': 'candidateGroups', 'candidateusers': 'candidateUsers'}.get(kind)
                tags = ({var_key(tag) for task in tasks for tag in model.attr(task, attribute).split(',')}
                        if attribute else {tag for task in tasks for tag in model.role_tags(task)})
                if any(var_key(part) not in tags for part in text.split(',')):
                    return False
            if kind in ('nodetype', 'gatewaytype'):
                identity = entry.get('node' if kind == 'nodetype' else 'gateway')
                if isinstance(identity, str) and var_key(text) != var_key(model.types.get(identity, '')):
                    return False
            if kind == 'listenerevent' and not any(
                    child.get('event') == text for node in scope if node in model.elements
                    for child in model.elements[node].iter() if local(child.tag).endswith('Listener')):
                return False
            if kind.endswith(('variable', 'variables')) or kind in ('input', 'output', 'inputs', 'outputs', 'addedoutput'):
                if not re.fullmatch(r'[\w*]+', text):
                    continue
                direction = 'output' if 'output' in kind else 'input' if 'input' in kind else None
                props = [prop for task in (tasks if direction else scope) for prop in model.properties(task)
                         if not direction or prop.writable == (direction == 'output')]
                names = {name for prop in props for name in prop.names}
                if direction is None or not tasks:
                    names.update(set_variables(model.all_expression_text()))
                    for node in scope:
                        names.update(model.condition_variables(node))
                        if node in model.flows:
                            names.update(el_variables(model.flows[node][2] or ''))
                pattern = '*'.join(var_key(part) for part in text.split('*'))
                if not any(fnmatchcase(var_key(name), pattern) for name in names):
                    return False
            if kind in ('condition', 'conditions', 'conditionexpression', 'conditionexpressions') and (
                    text.startswith(('${', '#{')) or re.match(r'^\w+\s*[<>=!]', text)):
                expressions = claimed_conditions(model, entry, direct, scope)
                candidates = {expression_key(cond) for cond in expressions}
                if not text.startswith(('${', '#{')):
                    candidates |= {part for cond in candidates for part in cond.split('&&')}
                if expression_key(text) not in candidates:
                    return False
    if isinstance(entry.get('flow'), str) and entry['flow'] in model.flows:
        src, target, _ = model.flows[entry['flow']]
        if entry.get('source', src) != src or entry.get('target', target) != target:
            return False
    return True


def valid_references(model, entry, cited):
    for key, identity in _cited(entry):
        kind = re.sub('ids?$', '', var_key(key))
        if identity not in model.elements and identity not in model.flows:
            return False
        if kind.endswith(('task', 'tasks')) and model.types.get(identity) != 'userTask':
            return False
        if kind.endswith(('gateway', 'gateways')) and not model.types.get(identity, '').endswith('Gateway'):
            return False
        if kind.endswith(('flow', 'flows')) and identity not in model.flows:
            return False
        if kind.endswith(('event', 'events')) and not model.types.get(identity, '').endswith('Event'):
            return False
    return claim_matches(model, entry, set(cited))


def changed(model, identity):
    if identity in model.flows:
        src, target, condition = model.flows[identity]
        return src not in ANCHORS or target not in ANCHORS or bool(condition)
    if identity not in model.elements:
        return False
    return (identity not in ANCHORS or any(prop.id not in ORIGINAL_FORM_PROPERTIES.get(identity, ())
            for prop in model.properties(identity)) or bool(set_variables(model.expressions_text(identity))))


def modification_ok(model: Model, entry) -> bool:
    summary = description(entry, ('description', 'change', 'how'))
    cited = {identity for _, identity in _cited(entry)}
    return (bool(re.search(r'[a-zA-Z]', summary)) and summary not in cited and any(changed(model, node) for node in cited)
            and valid_references(model, entry, cited))


def rule_elements(entry) -> list | None:
    if not isinstance(entry, dict):
        return None
    enforced = entry.get("enforced_by")
    if isinstance(enforced, (str, dict)):
        enforced = [enforced]
    if not isinstance(enforced, list) or not enforced:
        return None
    out = []
    for item in enforced:
        if isinstance(item, str):
            out.append(item.strip())
        elif isinstance(item, dict):
            value = next((item[k] for k in ("element", "element_id", "id", "node") if isinstance(item.get(k), str)), None)
            if value is None:
                return None
            out.append(value.strip())
        else:
            return None
    return out


def rule17_gateways(model: Model, d: dict) -> tuple[set[str], bool]:
    """Decision gateways after the inspection timer whose conditions read supplier risk (an
    output of the procurement check or sourcing, or a variable named for risk) or the executive
    waiver (its outputs, or a variable named for a waiver or override), and whether risk and
    waiver are both read: the Rule 17 guard (C30)."""
    timer = d["timer_boundary_event"]
    if not timer:
        return set(), False
    risk_vars = {var_key(n) for t in (d["sourcing_task"], d["procurement_task"]) if t
                 for p in model.writable(t) for n in p.names}
    waiver_vars = {var_key(n) for p in model.writable(d["executive_waiver_task"]) for n in p.names} \
        if d["executive_waiver_task"] else set()
    found, both, has_risk, has_waiver = set(), False, False, False
    for gateway in model.reach(timer):
        if not model.is_decision(gateway):
            continue
        variables = {var_key(v) for v in model.condition_variables(gateway)}
        risky = bool(variables & risk_vars) or any("risk" in v for v in variables)
        waived = bool(variables & waiver_vars) or any("waiver" in v or "override" in v for v in variables)
        if risky or waived:
            found.add(gateway)
        both |= risky and waived
        has_risk |= risky
        has_waiver |= waived
    return found, both or (has_risk and has_waiver)


def enforcing_elements(model: Model, d: dict) -> dict[str, set[str]]:
    """For each rule whose enforcing element follows from its text, the elements the discovery
    finds for it; its compliance entry must cite one of them, or a sequence flow into or out of
    one (a boundary event on such a task counts as well). Rules 16 and 21 are
    tied to the cost gateways by C32."""
    waivers = set(d["quality_waiver_tasks"])
    after_cv = {g for g in model.reach(d["capacity_verdict_gateway"], through_tasks=False) if model.is_decision(g)} \
        if d["capacity_verdict_gateway"] else set()
    waiver_gateways = {g for w in waivers for g in model.immediate_gateways(w)}
    # Rule 13 (Grade C is routed as failed sourcing): the grade gateway, what its branches meet
    # before the next user task (a rejection task included), and the gateways that route into
    # the mix adjustment (the adjustment triggers and their merge), loop guards aside
    grade = d["quality_grade_gateway"]
    grade_branches = set()
    if grade:
        for _, target, _ in model.outgoing(grade):
            grade_branches |= {target} | model.reach(target, through_tasks=False)
    mix = d["mix_adjustment_task"]
    into_mix = {g for g in model.elements if model.is_decision(g) and mix
                and mix in model.reach(g, through_tasks=False)} - set(d["loop_guards"])
    cost = {node for node in model.elements if model.is_decision(node) and
            _cost_thresholds(model, node, set(d['cost_variance_vars']))}
    kpi = {d['escalation_task'], d['escalation_end'], 'task_salesDemand', mix}
    sets = {
        'rule_1': {*ORIGINAL_FORM_PROPERTIES, d['procurement_task'], d['sourcing_task'], mix,
                   d['mix_precheck_task'], d['timer_boundary_event'], d['expedited_quality_task']},
        'rule_2': kpi | {PLAN, CAPACITY, d['sales_confirmation_task']},
        'rule_3': kpi | cost | {CAPACITY, d['cost_variance_task'], d['executive_cost_task'], d['sourcing_task']},
        'rule_4': kpi | {CAPACITY, d['mix_precheck_task'], d['sales_confirmation_task']},
        'rule_5': {mix, d['procurement_task'], d['sourcing_task'], d['risk_gateway'], d['sourcing_gateway']},
        'rule_7': {d['escalation_task'], d['escalation_end'], d['sales_gateway'], *d['loop_guards']},
        'rule_8': {CAPACITY, d['capacity_verdict_gateway'], d['sales_gateway']},
        'rule_8a': {d['capacity_verdict_gateway'], d['inclusive_merge'], *into_mix, mix},
        'rule_16': cost, 'rule_21': cost,
        "rule_6": {d["mix_precheck_task"], d["mix_validation_gateway"], *d["loop_guards"]},
        "rule_9": {d["sc_director_review_task"], d["sales_confirmation_task"], d["approval_split"],
                   d["approval_join"], d["sales_gateway"]},
        "rule_10": {d["capacity_verdict_gateway"], *after_cv},
        "rule_11": {d["quality_inspection_task"], d["quality_grade_gateway"]},
        "rule_12": {*waivers, *waiver_gateways},
        "rule_13": {grade, d["inclusive_merge"], *into_mix, *(grade_branches - ORIGINAL_ELEMENTS)},
        "rule_14": {*d['restriction_producers'], d["mix_adjustment_task"]},
        "rule_15": {d["timer_boundary_event"], d["expedited_quality_task"]},
        "rule_17": rule17_gateways(model, d)[0],
        "rule_18": {*d['restriction_producers'], d["mix_adjustment_task"], "task_procurementExecution"},
        "rule_19": {d["timer_boundary_event"], d["expedited_quality_task"]},
        "rule_20": {d["mix_adjustment_task"]},
        "rule_22": {*waivers, d["expedited_quality_task"], d["escalation_task"], d["executive_waiver_task"],
                    d["executive_cost_task"]},
    }
    out = {}
    for rule, elements in sets.items():
        elements = {e for e in elements if e and e in model.elements}
        accepted = set(elements)
        accepted |= {fid for fid, (s, t, _) in model.flows.items() if s in elements or t in elements}
        accepted |= {b for b, t in model.types.items() if t == "boundaryEvent"
                     and model.elements[b].get("attachedToRef") in elements}
        out[rule] = accepted
    return out


def _percent(n: float) -> float:
    return round(n * 100 if 0 < n < 1 else n, 6)


def _cost_thresholds(model: Model, gateway: str, cost_vars: set[str]) -> set[float]:
    out = set()
    keys = {var_key(v) for v in cost_vars}
    for _, _, condition in model.outgoing(gateway):
        if condition and {var_key(v) for v in el_variables(condition)} & keys:
            body = expression_key(condition)
            for number in el_numbers(condition):
                token = re.escape(format(number, 'g')) + r'(?:\.0+)?'
                if re.search(r'(?:>(?!=)|<=)\(*' + token + r'(?![\d.])', body) or re.search(
                        r'(?<![\d.])' + token + r'\)*(?:<(?!=)|>=)', body):
                    out.add(_percent(number))
    return out


def _entry_numbers(entry) -> tuple[set[float], set[float]]:
    """The numbers an entry states (in its text or as JSON numbers), and those its text marks
    as percentages."""
    text = " ".join(_strings(entry))
    text = re.sub(r"(?i)\b(rule|modification|mod|step|s|section)[\s_#-]*\d+[a-z]?\b", " ", text)
    text = re.sub(r"\b[A-Za-z_]+\d+\w*\b", " ", text)
    numbers = {_percent(float(n)) for n in re.findall(r"(?<![\w.])(\d+(?:\.\d+)?)(?![\w.])", text)}
    numbers |= {_percent(n) for n in _json_numbers(entry)}
    percents = {_percent(float(n)) for n in re.findall(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(?:%|percent|pct)", text, re.I)}
    return numbers, percents


def threshold_claims_ok(entry):
    if isinstance(entry, list):
        return all(threshold_claims_ok(item) for item in entry)
    if not isinstance(entry, dict):
        return True
    for key, value in entry.items():
        if not threshold_claims_ok(value):
            return False
        kind = var_key(key)
        if 'threshold' in kind or kind.endswith('above'):
            numbers, _ = _entry_numbers(value)
            allowed = {15} if 'finance' in kind else {25} if 'executive' in kind else {15, 25}
            if not numbers <= allowed:
                return False
        if kind == 'comparison' and isinstance(value, str) and re.search(r'>=|\bge\b', value):
            return False
    return True


def change_evidence(model, entry):
    def details(obj):
        if isinstance(obj, list):
            for item in obj:
                yield from details(item)
        if isinstance(obj, dict):
            for key, value in obj.items():
                if re.search('variable|input|output|condition|assigned|assignee|candidate|listenerevent', var_key(key)):
                    yield from (expression_key(text) for text in _strings(value))
                yield from details(value)
    return (frozenset(node for _, node in _cited(entry) if changed(model, node)), frozenset(details(entry)))


def check_compliance(model: Model, d: dict, structural, rules) -> dict:
    r: dict = {}
    mods = structural.get("modifications") if isinstance(structural, dict) else None
    mods = mods if isinstance(mods, dict) else {}
    rule_entries = rules.get("rules") if isinstance(rules, dict) else None
    rule_entries = rule_entries if isinstance(rule_entries, dict) else {}
    mod_ok = {}
    summaries = {key: re.sub(r'\W+|\d+', '', description(mods.get(key), ('description', 'change', 'how')).lower())
                 for key in REQUIRED_MODIFICATIONS}
    occurrences = Counter(summaries.values())
    changes = set()
    for key in REQUIRED_MODIFICATIONS:
        entry = mods.get(key)
        evidence = change_evidence(model, entry)
        mod_ok[key] = occurrences[summaries[key]] == 1 and evidence not in changes and modification_ok(model, entry)
        if mod_ok[key]:
            changes.add(evidence)
    enforcing = enforcing_elements(model, d)
    rule_ok = {}
    for name in REQUIRED_RULES:
        entry = rule_entries.get(name)
        cited = rule_elements(entry)
        rule_ok[name] = bool(cited and set(cited) & enforcing[name] and
                             re.search('[A-Za-z]', description(entry, ('text', 'description', 'how'))) and
                             all(node in model.types or node in model.flows for node in cited) and
                             valid_references(model, entry, cited))
    rule_ok['rule_12'] &= model.joint_signoff(set(d['quality_waiver_tasks']))
    rule_ok['rule_18'] &= check_data_flow(model, d)['e6_restriction_reaches_both_consumers']
    rule_ok['rule_20'] &= numeric_proposal(model, d['mix_adjustment_task'])
    r["modifications"] = mod_ok
    r["rules"] = rule_ok
    # C30: Rule 17 guard on the timer path, documented in rule_17
    r["check_30_rule17_structural_match"] = bool(rule_ok.get("rule_17")) and rule17_gateways(model, d)[1]
    # C32: thresholds stated in rule_16 / rule_21 equal those of the cost gateways they cite
    cost_vars = set(d["cost_variance_vars"])
    c32 = bool(cost_vars)
    for name in ("rule_16", "rule_21"):
        cited = rule_elements(rule_entries.get(name)) or []
        gateways = [c for c in cited if model.is_decision(c) and _cost_thresholds(model, c, cost_vars)]
        if not gateways:
            c32 = False
            continue
        thresholds = set().union(*(_cost_thresholds(model, g, cost_vars) for g in gateways))
        numbers, percents = _entry_numbers(rule_entries[name])
        required = {15} if name == 'rule_16' else {15, 25}
        c32 &= (rule_ok[name] and threshold_claims_ok(rule_entries[name]) and required <= thresholds and required <= numbers and
                percents <= {15, 25} and thresholds <= {15, 25})
    r["check_32_cost_thresholds_consistent"] = c32
    # C33: rationale outputs on the override tasks
    overrides = [(task, 'waiver_rationale') for task in d['quality_waiver_tasks']] + [
        (d['expedited_quality_task'], 'expedited_rationale'), (d['escalation_task'], 'escalation_rationale'),
        (d['executive_cost_task'], 'executive_cost_rationale'), (d['executive_waiver_task'], 'executive_waiver_rationale')]
    r['check_33_rationale_on_overrides'] = bool(d['quality_waiver_tasks']) and all(
        task and reason_output(model, task, field) for task, field in overrides)
    passed = sum(mod_ok.values()) + sum(rule_ok.values()) + sum(
        r[k] for k in ("check_30_rule17_structural_match", "check_32_cost_thresholds_consistent",
                       "check_33_rationale_on_overrides"))
    total = len(mod_ok) + len(rule_ok) + 3
    r["passed"], r["total"] = passed, total
    r["score"] = passed / total
    return r


def fraction(checks: dict) -> float:
    values = [v for v in checks.values() if isinstance(v, bool)]
    return sum(values) / len(values) if values else 0.0
