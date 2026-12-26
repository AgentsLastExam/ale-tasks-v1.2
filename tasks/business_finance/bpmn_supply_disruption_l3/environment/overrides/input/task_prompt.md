# Task: Supply Chain BPMN Workflow Adaptation (L3 Hardened)

You are a supply chain BPM consultant responsible for redesigning LY Juice Company's monthly production scheduling workflow in Flowable BPMN 6.5.0.

This is the **L3 hardened assignment** with a compound disruption:
1. raw material supply shortage,
2. incoming material quality hold.

Your redesign must satisfy business, governance, cross-layer consistency, and escalation constraints while preserving original process anchors.

## Your Goal

Produce a modified process that correctly handles the compound disruption and passes L3 runtime and evaluator checks.

## Inputs You Must Use

| File | Purpose |
|------|---------|
| `starter_project/original_process.bpmn20.xml` | Original deployed process |
| `starter_project/disruption_scenario_L3.md` | Compound disruption context + L3 constraints |
| `starter_project/business_rules_L3.md` | Authoritative L3 rules (1..22, including 8a) |
| `starter_project/org_hierarchy.json` | Role authority and assignment constraints |
| `starter_project/test_scenarios_L3.json` | 67 L3 scenarios (63 replayed by the evaluator) |

## Authoritative Precedence

When sources disagree:
- `business_rules_L3.md` is authoritative for rule priority and constraints.
- `org_hierarchy.json` is authoritative for role/authority assignment.

## Required BPMN Outcomes

Your modified process must:
- preserve the original anchored elements and their IDs (the start event, the seven original user tasks, the two parallel gateways and `endEvent`; their flows may be rewired), and keep the seven original user tasks' form properties, assignees and candidate groups,
- use process definition key **`monthlyProductionScheduling_modified_L3`**,
- implement supply risk routing, sourcing branch, quality inspection/grade handling, waiver logic, cost variance gate, parallel director review, state-dependent re-validation, bounded loop with counter, and terminal escalation,
- apply the cost tiers to resolved alternative sourcing: no financial review at or below 15%; Finance approval above 15% through 25%; both approvals above 25%. Executive reviews after Finance finishes even if Finance refused. Executive approval with conditions cannot override Finance. Any refusal requires mix adjustment, director approvals and capacity re-validation before proceeding,
- require separate Grade B decisions by the QA Lead and Supply Chain Lead, with either able to refuse. Citing a waiver step without both authorized decision tasks does not establish Rule 12. On repeated mix pre-validation failures, escalate after the third proposal (S57),
- use an inclusive merge for overlapping triggers (S43–45); preserve original element types and form contracts, and release both execution tasks in parallel only after plan confirmation,
- keep all new task nodes as `userTask` (no custom Java delegates),
- maintain typed `formProperty` data flow (`in_*` / `out_*`) for new tasks — every new task's `in_*` property must have a matching `out_*` producer on a **topological predecessor** in the BPMN sequence-flow graph (see "Evaluation Method" below),
- rejoin successful exception handling into the main flow (closed-loop),
- route last-resort escalation to a separate terminal end event,
- use variable-based gateway expressions (`${...}`) only,
- define default flows on new exclusive gateways,
- include `<documentation>` for each new user task,
- produce rationale/justification output on every manual override path (waiver, expedited decision, escalation).

## Flowable Runtime Constraints

Flowable 6.5.0 evaluates EL expressions **strictly** — any undefined variable causes a runtime error, not a fallback. When designing your process:
- Every variable referenced in a gateway condition (`${varName == ...}`) must be guaranteed to exist as a process variable when that gateway is evaluated. If a variable is produced by a task on a conditional branch, you must ensure it has a default/initial value for paths that skip that branch.
- Role assignee expressions (e.g., `${qualityAssuranceLead}`) require the named variable to be set as a process variable before the task is instantiated.
- Default flows on exclusive gateways must **not** have condition expressions — they serve as the fallback when no conditional flow matches.
- Task completion variables (set via `formProperty` outputs) become process-scoped variables available to all downstream elements.

## Phases

### Phase 1: Requirements Analysis
Read all L3 input files and reconcile constraints into one coherent control-flow/data-flow design. Pay special attention to L3 additions: conflicting precedence rules, quantitative consistency, temporal constraints, and traceability obligations.

### Phase 2: BPMN Redesign
Edit BPMN XML to satisfy all L3 structural, quality, and authority constraints.

### Phase 3: Deployment
Deploy modified BPMN to the local Flowable service, where the original definition is already deployed. Keep original definition intact.

### Phase 4: Runtime Testing (L3)
Validate the modified process against the staged scenario definitions in `starter_project/test_scenarios_L3.json`.

You may use local Python tooling or ad hoc scripts to drive the Flowable REST API, but keep the resulting `test_results.json` consistent with the BPMN you actually deployed.

### Phase 5: Compliance Artifacts
Produce:
1. `structural_changes.json` with top-level `modifications` map and keys `modification_1`..`modification_18`
2. `business_rules_compliance.json` with top-level `rules` map and keys `rule_1`..`rule_22` (including `rule_8a`)

Compliance artifacts must be **consistent with the actual BPMN structure** — the evaluator cross-validates that documented rules match gateway conditions, threshold values, and data flow in the XML.

## Evaluation Method

Your output is scored by an evaluator that deploys your exact BPMN to a Flowable 6.5.0 of its own, **replays the 63 behavioural scenarios** of `starter_project/test_scenarios_L3.json` through the REST API, and parses the BPMN XML for the structural sections. The instruction gives the replay contract (start variables, how scenario fields reach your tasks, timers, assertions). The evaluator checks six sections:

| Section | Weight | What it checks |
|---------|--------|---------------|
| A. Structural topology | 30% | Detection of required elements (tasks, gateways, boundary events) by the scenario fields their tasks take, their roles and their position, and their connectivity via sequence-flow graph traversal |
| B. Scenario replay | 25% | The share of 63 scenarios meeting their assertions and the instruction's supplemental checks for vetoes, authority, clearance, financial boundaries, retained override reasons, numeric proposals and restriction handoffs |
| C. Compliance cross-validation | 15% | Compares `structural_changes.json` and `business_rules_compliance.json` against the actual BPMN XML: cited element IDs exist, each rule cites the element that enforces it, documented cost thresholds equal the gateway conditions, the Rule 17 guard and rationale outputs exist |
| D. Anti-gaming | 10% | Checks variable-based conditions, path sensitivity on selected replays and whether new branches can reach an end; not exhaustive branch execution |
| E. Data flow | 10% | For each new task's `in_*` form property, traces the BPMN sequence-flow graph to verify a matching `out_*` producer exists on a topological predecessor |
| F. Role-data coupling | 10% | Verifies role assignments on new tasks match the org hierarchy and authority escalation rules |

**Scoring**: each section contributes `weight × (fraction of checks passed within that section)`. A perfect score is 1.0.

### Data flow topology rule

Flowable process variables are globally scoped at runtime, but the evaluator enforces **topological producer-consumer chains**: a task's `in_*` variable must have a producer (`out_*`) on a task that is a graph predecessor via sequence flows (a boundary event counts as a successor of the task it is attached to). If task B consumes `in_foo`, there must be a task A with `out_foo` such that A is reachable from the start event and B is reachable from A by following sequence flows forward. Variables produced on conditional branches that may be skipped must still have topological predecessors — use convergence gateways or default values at the branching point so the evaluator can trace the chain.

## Required Output Schemas

### `test_results.json`

Keep the original deployment, validate beside it and record what you observed. All four files are required; local service state, testing method and self-reported passes do not earn points. See the instruction's additional replay conventions for variable binding, SKU shares, restriction text, approval variants and rationale fields.

```json
{
  "process_definition_key": "monthlyProductionScheduling_modified_L3",
  "total_scenarios": 67,
  "scenarios": [
    {
      "scenario_id": "S01",
      "description": "Normal monthly scheduling cycle — no disruption",
      "pass": true,
      "actual_path": ["startEvent", "task_salesDemand", "task_productionSchedule", "..."],
      "ended": true,
      "steps_executed": 9
    }
  ]
}
```

Give each scenario entry a boolean `"pass"` field. Use the top-level key `"scenarios"` for the array.

### `structural_changes.json`

```json
{
  "description": "L3 structural modifications for compound disruption handling",
  "modifications": {
    "modification_1": {
      "name": "Procurement Availability Confirmation",
      "description": "New node inserted before capacity confirmation where Procurement Lead checks key material availability",
      "elements": {
        "node": "task_procurementAvailability",
        "node_type": "userTask",
        "assigned_to": "procurementLead",
        "candidate_groups": "procurement",
        "key_output_variable": "out_supply_status",
        "inserted_between": {"after": "task_skuSequencing", "before": "gw_supplyRisk"}
      }
    }
  }
}
```

Keys: `modification_1` through `modification_18`, in any order. Describe distinct changes and cite their changed elements. Task, variable, role and condition claims must match the cited XML. If two changes use the same elements, identify their distinct variables, assignments or conditions.

### `business_rules_compliance.json`

```json
{
  "description": "L3 business rule compliance mapping",
  "rules": {
    "rule_1": {
      "text": "Prioritize on-time delivery",
      "priority": "Highest",
      "enforced_by": [
        {
          "element": "task_capacityConfirmation",
          "how": "Capacity confirmation checks production capacity availability"
        }
      ]
    }
  }
}
```

Keys: `rule_1` through `rule_22` (including `rule_8a`). Each rule's `enforced_by` elements must reference actual BPMN element IDs, including the element that enforces the rule (the instruction lists them).

## Deliverables

Write these required files under `output/`:

1. `modified_process.bpmn20.xml`
2. `structural_changes.json`
3. `business_rules_compliance.json`
4. `test_results.json`

You may also write `deployment_log.json` as an optional diagnostic artifact, but it is not part of the scored output contract.

## Important Notes

- Flowable REST API base URL: `http://localhost:8080/flowable-task/process-api/`
- Credentials: `admin` / `test`
- Set role assignee variables to `"admin"` for runtime testing (including L2/L3 roles like quality assurance lead and finance controller).
- Scenario outcomes are grouped under abstract business keys; each field reaches your BPMN through the writable form property of the same name on the task being completed, and is stored as that property's variable and under its id without `in_`/`out_` (see the instruction).
- Gateway conditions that reference variables produced on conditional branches require those variables to have default/initial values to avoid runtime errors on alternative paths.
