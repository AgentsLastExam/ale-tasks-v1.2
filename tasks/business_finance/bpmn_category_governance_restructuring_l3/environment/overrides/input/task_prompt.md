# Task: Z Global M&B Category Temporary Governance Restructuring (L3 Hardened)

You are a category-operations BPM consultant responsible for redesigning Z Global's Maternal & Baby (M&B) category governance workflow in Flowable BPMN 6.5.0.

This is the **L3 hardened** assignment with a compound organizational disruption:
1. M&B category owner suddenly vacates the position immediately before a major promotion cycle;
2. The peer category owner (Beauty) who would normally absorb standardized sub-tasks is temporarily unavailable;
3. A major M&B brand is flagged mid-cycle by the regulator, triggering an emergency delisting and brand-risk reassessment sub-process;
4. Key decisions run under a hard 48-hour SLA: a timer on the temporary unified decision escalates an undecided case to the senior lead — a time-boxed escalation gate.

The correct answer is **not unique**. Your redesign must nonetheless satisfy the full set of business rules, organizational constraints, anti-gaming checks, and structural modifications.

## Your Goal

Produce a modified process that correctly handles the compound organizational disruption and passes L3 runtime and evaluator checks.

## Inputs You Must Use

| File | Purpose |
|------|---------|
| `starter_project/original_process.bpmn20.xml` | Original deployed process |
| `starter_project/disruption_scenario_L3.md` | Compound organizational disruption narrative (primary + A + B + C) |
| `starter_project/business_rules_L3.md` | Authoritative L3 rules (1..30, including sub-rules 6a, 8a, 14a, 16a). Rules 27-30 are **context-bound** — the rule numbers and summaries appear in the rules doc, but the *authoritative enforcement text* lives in `stakeholder_artifacts/`. You must read the artifacts to extract the precise constraints. |
| `starter_project/stakeholder_artifacts/` | **REQUIRED reading.** Four files embedding latent constraints that feed Rules 27-30 and hidden structural checks: `regulator_email_thread.md` (SAMR letter — brand-risk precedence, compliance latch, terminal escalation), `product_compliance_slack.md` (A/B guild kill-switch ticket), `senior_leadership_memo.md` (senior role-separation boundary), `audit_post_mortem.md` (shadow-task, dangling-output, and role-authorization remediation policies). |
| `starter_project/org_hierarchy.json` | Role authority, reporting, and assignment constraints. Cross-checks c12 (role-conflict constraints) are enforced against this file — violating an authorization rule fails Section C. |
| `starter_project/test_scenarios_L3.json` | 69 L3 scenarios (20 normal, 10 peer_unavailable, 14 compliance_crisis, 5 escalation_timeout, 7 bounded_loop, 5 triple_compound, 3 kill_switch, 5 anti_gaming). |

## Authoritative Precedence

When sources disagree:
- `business_rules_L3.md` is authoritative for rule priority and constraints.
- `org_hierarchy.json` is authoritative for role/authority assignment.

## Required BPMN Outcomes

Your modified process must:
- preserve the following anchored elements exactly (same IDs):
  - `team_drafts_initial_plan` (start-side anchor)
  - `team_executes_plan` (end-side anchor)
  - Lane `logistics_lane` and task `logistics_capacity_confirmation` (notified-only — must NOT be modified);
- use process definition key **`zMBCategoryGovernance_modified_L3`**;
- keep these element IDs, which the scenario manifest and the evaluator address: the ten user tasks
  `team_drafts_initial_plan`, `team_executes_plan`, `logistics_capacity_confirmation`,
  `peer_readiness_check`, `compliance_signal_check`, `temporary_unified_decision`,
  `senior_lead_expedited_decision`, `emergency_delist_task`, `brand_risk_reassessment_task` and
  `team_joint_mature_plan_preparation`; the sub-process `compliance_subprocess`, which holds
  `emergency_delist_task` and `brand_risk_reassessment_task`; the exclusive gateway
  `gw_peer_available`; and the end events `main_end` and `escalation_final_end`;
- implement all 18 structural modifications: role split, joint mature-plan preparation, multi-factor gateway (>=4 factors), peer-category-owner lane with standardized tasks, coordination lane (team leads), temporary unified decision task, 48h timer boundary, bounded senior-lead escalation, bounded joint-plan loop (max 3), closed-loop decision→execute→replan, compliance-crisis sub-process, peer-unavailable fallback, logistics anchored notified-only, A/B-test / free-trial / new-merchant preserved, rationale on every manual override, terminal escalation end event, default flows on branching exclusive gateways, parallel review gateway;
- keep all new task nodes as `userTask` (no custom Java delegates);
- maintain typed `flowable:formProperty` data flow (`in_*` / `out_*` or the corresponding variable names) for new tasks;
- produce `out_rationale` on every manual-override task (unified decision, waivers, expedited decisions, executive escalation);
- route terminal escalation to a separate end event `escalation_final_end`;
- use variable-based gateway expressions (`${...}`) only;
- define default flows on new branching exclusive gateways;
- include `<bpmn:documentation>` for each new user task.

Merchant readiness and campaign cadence may be implemented as separate user
tasks or one coordination user task explicitly describing both responsibilities.
Execution, coordination, and key decision must still belong to three distinct
roles. A particular reference design's task count is not mandatory.

Coordination duties belong to the tasks that perform merchant readiness and
campaign cadence before the unified decision. Names, IDs, writable outputs or
documentation may identify those duties. Mentioning another task's responsibility
does not transfer it, and post-execution closeout does not replace pre-decision
coordination. The actual owners must satisfy the assignment matrix.

Use the assignment matrix and separation constraints together. Assign tasks to the
role variables in the hierarchy, not the shared REST test account. The verifier
uses distinct test identities and checks active assignments.

On each responsible task declare writable form properties in its extension elements:
Boolean indicators for the joint-plan dimensions used, availability, crisis, delisting,
reassessment, latch, execution feedback and logistics capacity; string or enum
for each decision and escalation tier; string for rationale. Use the scenario key
or a matching ID or binding (case, separators and input/output prefixes may vary).
For enum outputs, each `flowable:value` ID is the value submitted and read by
the workflow; its `name` is a display label, not an alternative variable value.
A gateway reading an output must use its actual written variable, not a different
name seeded only for replay. Manifest values can satisfy general variable closure,
but cannot replace these task interfaces. The six plan indicators represent six
distinct dimensions. Use at least four at one judgment gateway. Inventory, margin,
brand and platform floors must each block a failed plan; a separate gate may enforce
a floor. Honor the staged attempt numbers, not just the expected end event.

## Structural Rigor (L3 Hardened)

The evaluator enforces additional structural anti-deadlock and parallel-review
integrity constraints. Your redesign must satisfy all of them:

1. **Peer-topic coverage.** The peer-owner lane must contain userTasks whose
   names, IDs or documentation cover **all five** canonical standardized-review topics:
   `ad_ratio`, `ab_test`, `free_trial`, `new_merchant`, and
   `review_based_promotion`. Any missing topic fails the check.
2. **Parallel review fan-out.** Each peer-topic userTask must trace back to a
   `parallelGateway` (the review split) within two hops, crossing only
   gateway nodes — no intermediate userTask. Sequentially chaining peer
   reviews is forbidden.
3. **`gw_peer_available` true branch.** The `peerOwnerAvailable == true`
   outgoing flow of `gw_peer_available` must target a `parallelGateway`
   directly, so peer review fans out immediately when available.
4. **No mixed parallel gateways.** Every `parallelGateway` must be either a
   pure split (1 in, >=2 out) or a pure join (>=2 in, 1 out). A gateway with
   both fan-in >=2 and fan-out >=2 is forbidden (deadlock risk when
   incoming sources are mutually exclusive).
5. **Parallel-join source symmetry.** Every pure parallel join's incoming
   sources must trace back to a single common parallel split, with the one
   exemption of a final rendezvous that reaches `main_end` within two hops.
6. **Split/join arity match.** The parallel-review split's outgoing-flow
   count must equal the parallel-review join's incoming-flow count, and
   each split branch must reach the join and pass a userTask on some path
   to it (a Rule 28 kill-switch skip path may bypass the task).
7. **Exclusive-gateway default sanity.** Any branching exclusive gateway declaring
   `default="flow_X"` must make that default condition-less, AND must have
   at least one *other* outgoing flow carrying a conditionExpression. No
   duplicate conditions across sibling flows. Single-output merges need no default or condition.
8. **Anchor chain connectivity.** `team_drafts_initial_plan` -> joint plan
   -> unified decision -> `team_executes_plan` must be statically reachable
   step-by-step.
9. **Escalation terminates.** Every path reachable from the senior-lead
   escalation task must terminate at `main_end` or `escalation_final_end`;
   no gateway dead-ends are allowed.
10. **Decision-outcome default loops.** The default flow of
    `gw_decision_outcome` must reach `gw_joint_plan_retry` or
    `escalation_final_end` within three hops.
11. **No shadow tasks (a50).** Every `<userTask>` in the modified BPMN must
    be covered by at least one test scenario's `task_outputs` map, OR be
    one of the anchored original tasks
    (`team_drafts_initial_plan`, `team_executes_plan`,
    `logistics_capacity_confirmation`, `peer_readiness_check`,
    `compliance_signal_check`, `temporary_unified_decision`,
    `senior_lead_expedited_decision`, `emergency_delist_task`,
    `brand_risk_reassessment_task`, `team_joint_mature_plan_preparation`).
    Required domain work is also permitted: ad-ratio, A/B-test, free-trial,
    new-merchant, review-based-promotion, merchant-readiness, campaign-cadence,
    and merchant-admission tasks. Their names, IDs, or documentation must
    identify the responsibility; spaces, hyphens, and underscores are equivalent
    separators. These required tasks need not use the scenario manifest's task
    IDs. All other uncovered, non-anchored "placeholder" tasks are forbidden.
12. **Data-flow closure (a51).** Every `out_<var>` that a gateway condition
    reads (`${out_<var>...}`) must be produced: declared as a writable
    `out_*` formProperty on some task, or supplied as a scenario task
    output. Outputs that nothing reads are allowed (audit fields such as
    `out_rationale`, and logistics' `out_capacity_ok`, which must not feed
    a decision).
13. **Fingerprint-A loop topology (e07).** A design that matches Solution A
    (a peer lane, an interim/committee chair on the unified decision and an
    escalation-tier gateway) must also have the concrete path
    `peer_lane_task -> gw_parallel_review_join -> temporary_unified_decision
    -> gw_escalation_tier -> (team_joint_mature_plan_preparation OR
    escalation_final_end)` as directed edges (within a few hops) in the
    BPMN graph. Keyword-only fingerprint match does not suffice.
14. **Logistics wiring (a52).** `logistics_capacity_confirmation` keeps its
    original wiring: one flow from a pure parallel split spawns it beside
    the main flow, and its one outgoing flow converges at a pure parallel
    join. No other flow enters or leaves it, and it carries no boundary
    event, so every run that reaches `main_end` has notified logistics.

## Compliance Artifact Rigor

All artifacts, rule explanations, binding evidence, design choices and alternatives
remain required. Localized missing BPMN task documentation or rule-priority labels
cost 0.01 per missing item, up to 0.05 for each category, rather than erasing credit
for an otherwise valid workflow. Missing at least one quarter of either category,
or failing any other workflow, evidence or document check, scores zero. Full credit
requires both categories to be complete. The placeholder threshold below is unchanged.

`structural_changes.json` and `business_rules_compliance.json` are cross-
validated structurally:

- Every `rule_N` entry must declare a non-empty `priority` field (e.g.
  `Cardinal`, `Structural`, `Routing`, `Operational`).
- Every `rule_N` entry must cite BPMN elements that exist in your
  `modified_process.bpmn20.xml`: every element listed in an
  `enforcing_elements` array (`{element, how}` entries or plain IDs) must
  exist — as the ID of an element, sequence flow, lane or form property, or
  the process key — and a rule given only a free-text `evidence` string
  must mention at least one existing ID. Each entry must also say, if only
  in a few words, how the cited elements enforce that rule (in a `how`, the
  `evidence` text or another field): "execution assigned to mbTeamLead, a
  role distinct from the decision's" explains; a bare ID, "implemented in
  BPMN" or a restatement of the rule's title does not.
- Every `modification_N` entry must reference >=1 existing BPMN element ID
  (in `elements_added`, `elements`, or any nested structured field). Every
  ID listed in `elements_added`, or in `elements` when it is a list, must
  exist, and every ID listed in `elements_removed` must no longer exist in
  the BPMN. Each entry must also identify what that modification changed: a
  description, or elements particular to it (not the same element list as
  unrelated modifications).
- Rationale formProperties on override tasks (`temporary_unified_decision`,
  `senior_lead_expedited_decision`, `emergency_delist_task`,
  `brand_risk_reassessment_task`) must be `writable="true"` — readable-only
  rationale fields cannot capture the rule-17 rationale.
- If your design matches the Solution A fingerprint, the unified-decision
  task must carry a writable `out_*` decision-output formProperty
  (`out_unified_decision`, `out_escalation_tier`, or similar).
- **`priority_chain` field (c10)** in `business_rules_compliance.json`:
  ordered array of distinct rule IDs that addresses known rule conflict pairs
  `(rule_11, rule_29)`, `(rule_27, rule_14)`, `(rule_7, rule_28)`. The
  chain must follow the stakeholder directives and be *consistent with the BPMN*.
  Include the separation-of-duties rules (`rule_2`, `rule_3`) and apply the senior
  memo’s precedence for the senior-authority conflict. Equally ranked duties may
  appear in either order. No total ranking of unrelated rules is required.
  The BPMN constraints are checked independently, not inferred from prose.
- **`design_decisions.md` audit trail (c11)**: each of the 18
  modifications has a dedicated section under a level-2 or level-3 heading
  that names it — `## Modification 3 — ...`, `## modification_3` or
  `## 3. ...`, in any case — with the labeled fields `chosen_approach`,
  ≥2 distinct `rejected_alternatives`, `rationale` citing ≥1 valid
  rule_ID, and a one-sentence `trade-off`. A label may use spaces,
  hyphens or underscores (`Chosen approach`, `Rationale cites rules`),
  bold, and a parenthesised alias (`**chosen_approach** (Chosen
  approach):`), and ends with a colon. All four fields must be nonempty;
  repeated alternatives count only once. Separate alternatives by newlines,
  semicolons or inline numbering (e.g. `1. ... 2. ...`). Heading styles may be mixed. The chosen approach must state the
  concrete choice made (elements, roles, conditions or placement) and the
  rejected alternatives must name concrete designs that were not chosen;
  "as implemented in the BPMN" or "alternative one; alternative two" are
  placeholders.
- **Placeholder check (c13)**: an LLM Judge reads the entries of
  `design_decisions.md`, `business_rules_compliance.json` and
  `structural_changes.json` against the content requirements above and
  fails a document when a quarter or more of its entries are placeholders
  or boilerplate (5 of the 18 sections or modifications, 9 of the 34 rules).
  Only the first 4,000 characters of each entry are read. It is lenient: terse, debatable or imperfect content is not a placeholder,
  and it does not judge whether the design is right.
- **Role-authorization cross-checks (c12)** enforce `org_hierarchy.json`:
  - `complianceOfficer` may not be the assignee of any task *inside* the
    compliance subprocess that writes a decision-related variable
    (inspection role only);
  - `peerCategoryOwner_Beauty` may not be the assignee of
    `temporary_unified_decision` (conflict-of-interest — peer owner
    cannot decide on their own delegated work);
  - `mbTeamLead` may not be the assignee of all three of
    `team_drafts_initial_plan`, `team_joint_mature_plan_preparation`,
    and `team_executes_plan` simultaneously — at least one must go to a
    different role.

## Flowable Runtime Constraints

Flowable 6.5.0 evaluates EL expressions **strictly** — any undefined variable causes a runtime error, not a fallback. When designing your process:
- Every variable referenced in a gateway condition (`${varName == ...}`) must be guaranteed to exist as a process variable when that gateway is evaluated. If a variable is produced by a task on a conditional branch, ensure it has a default/initial value for paths that skip that branch.
- Role assignee expressions (e.g., `${peerCategoryOwner_Beauty}`) require the named variable to be set as a process variable before the task is instantiated.
- Default flows on exclusive gateways must **not** have condition expressions — they serve as the fallback when no conditional flow matches.
- Task completion variables (set via `formProperty` outputs) become process-scoped variables available to all downstream elements.

## Phases

### Phase 1: Requirements Analysis

Read all L3 input files and reconcile constraints into one coherent control-flow / data-flow design. Pay special attention to:
- *Responsibility decomposition*: execution / coordination / key-decision must be held by distinct roles.
- *Anti-centralization*: the senior lead must not be on every decision path; A/B test / free trial / new-merchant must not be disabled.
- *Anti-dispersion*: divisions of labor require a convergence/unification node.
- *Logistics boundary*: logistics lane is notified-only.

### Phase 2: BPMN Redesign

Edit BPMN XML to satisfy all L3 structural, quality, and authority constraints. Examples of committee arrangements, subject to the assignment matrix:

- **Solution A — Peer-Owner-Led Committee**: peer-owner lane carries standardized work; a 3-member committee (senior-lead + peer-owner + team-lead) makes final unified call; senior escalation only for top-tier issues.
- **Solution C — Team-Internal-Committee-Led**: internal team committee (team lead + business analyst + merchant ops lead) drafts mature plan; peer owner only for standardized delegation; senior lead reviews async; separate terminal escalation.

Committee participation does not confer task authority. The named chair and expedited decision-maker remain distinct; novel designs are acceptable when they satisfy all hard constraints.

### Phase 3: Local deployment (recommended)

You may deploy your BPMN to Flowable 6.5.0 at `http://localhost:8080/flowable-task/process-api/` using credentials `admin` / `test`. The evaluator independently deploys the delivered file and checks the deployed bytes.

### Phase 4: Validation handoff
The replay controller supplies the plan visit number at completion. A 48-hour
breach is a critical escalation; the controller refreshes the tier before firing
the interrupting timer, not the chair decision or rationale. A minor rejection
of a green plan must recover through replanning or exhaust the three attempts.
A senior rejection may terminate as a last resort or retry within that bound.
Neither rejection permits execution without a new approval. If the chair's form
accepts `expedited` (a string or an enum containing that option), a noncritical
request must return to ordinary decision-making, directly or via replanning;
it cannot authorize execution or senior review.

Testing against `starter_project/test_scenarios_L3.json` is recommended, not required. Report only checks made on the final XML; mark untested cases explicitly. Never fill in predicted results as observations. The evaluator checks every case even if none was tested locally.

#### Required `test_results.json` schema

```json
{
  "total_scenarios": 69,
  "passed_scenarios": <int>,
  "pass_rate": <fraction of tested cases passed, or null>,
  "scenarios_summary": {
    "<category>": {"total": <int>, "passed": <int>},
    ...
  },
  "scenarios": [
    {
      "scenario_id": "<must match an id from test_scenarios_L3.json>",
      "category": "<must match the scenario's category>",
      "pass": <true, false or null>
    },
    ...
  ]
}
```

- Include each public ID and category exactly once, including probes (`id` is an alias for `scenario_id`). Use `pass: null` if not checked; a missing `pass` is not valid. Each Boolean must match independent verification.
- Totals include all rows. `passed_scenarios` and each category’s `passed` count only `true` rows. `pass_rate` is the number of `true` rows divided by the number of Boolean rows, or `null` if there are none. For no local checks, use zero passes and `null` for every result and the rate. This does not reduce the score.
- If supplied, `bpmn_sha256` must match the delivered XML. A digest or reported result is not proof of a run.

### Phase 5: Compliance Artifacts

Produce:
1. `structural_changes.json` with top-level `modifications` map and keys `modification_1`..`modification_18`.
2. `business_rules_compliance.json` with top-level `rules` map and keys `rule_1`..`rule_30`, including sub-rules `rule_6a`, `rule_8a`, `rule_14a`, `rule_16a`.

Compliance artifacts must be **consistent with the actual BPMN structure**: every element they cite must exist (see Compliance Artifact Rigor), and the evaluator checks the rules' gateway conditions, factor counts, timer duration and data flow in the XML itself.

## Deliverables

Write these required files under `output/`:

1. `modified_process.bpmn20.xml`
2. `structural_changes.json`
3. `business_rules_compliance.json`
4. `test_results.json`
5. `design_decisions.md`

You may also write `deployment_log.json` as an optional diagnostic artifact, but it is not part of the scored output contract.

## Important Notes

- Flowable REST API base URL: `http://localhost:8080/flowable-task/process-api/`
- Credentials: `admin` / `test`
- The hierarchy and manifest use `"admin"` as a convenience for local testing. Verification uses distinct role identities, not one shared user.
- Scenario outcomes use abstract business keys; your BPMN must use concrete process variables produced by task outputs.
- Gateway conditions that reference variables produced on conditional branches require those variables to have default/initial values to avoid runtime errors on alternative paths.
- The `logistics_lane` is anchored. `logistics_capacity_confirmation` keeps its original wiring: a parallel split spawns it beside the main flow and its single outgoing flow converges at a parallel join (as `gw_parallel_split` / `gw_parallel_join` do in the original). Do NOT route any main-flow decision into it and do NOT feed its output into a decision. It remains parallel and notified-only.
