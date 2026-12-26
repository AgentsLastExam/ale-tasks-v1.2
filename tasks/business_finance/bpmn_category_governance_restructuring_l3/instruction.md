You are working on a Linux machine with Python 3.12 (with `requests` and `lxml`), curl, and a local Flowable 6.5.0 service.

## Your Task
Redesign Z Global's Maternal & Baby category governance workflow in Flowable BPMN 6.5.0 so it handles a compound organizational disruption:
1. the M&B category owner vacancy immediately before a promotion cycle
2. temporary Beauty peer-owner unavailability
3. a regulator-triggered emergency delisting and brand-risk reassessment
4. a hard 48-hour SLA on the temporary unified decision, after which the case escalates to the senior lead

## Visible Inputs
- task prompt: `/media/user/data/agenthle/business_finance/bpmn_category_governance_restructuring_l3/base/input/task_prompt.md`
- starter project directory: `/media/user/data/agenthle/business_finance/bpmn_category_governance_restructuring_l3/base/input/starter_project`
- original BPMN: `/media/user/data/agenthle/business_finance/bpmn_category_governance_restructuring_l3/base/input/starter_project/original_process.bpmn20.xml`
- disruption scenario: `/media/user/data/agenthle/business_finance/bpmn_category_governance_restructuring_l3/base/input/starter_project/disruption_scenario_L3.md`
- business rules: `/media/user/data/agenthle/business_finance/bpmn_category_governance_restructuring_l3/base/input/starter_project/business_rules_L3.md`
- org hierarchy: `/media/user/data/agenthle/business_finance/bpmn_category_governance_restructuring_l3/base/input/starter_project/org_hierarchy.json`
- scenario suite: `/media/user/data/agenthle/business_finance/bpmn_category_governance_restructuring_l3/base/input/starter_project/test_scenarios_L3.json`
- stakeholder artifacts: `/media/user/data/agenthle/business_finance/bpmn_category_governance_restructuring_l3/base/input/starter_project/stakeholder_artifacts`
- original diagram: `/media/user/data/agenthle/business_finance/bpmn_category_governance_restructuring_l3/base/input/starter_project/original_process_diagram.png`

## What You Must Do
1. Read the staged task materials.
2. Modify the BPMN while preserving the anchored elements and the required element IDs listed in the task prompt.
3. Use process definition key `zMBCategoryGovernance_modified_L3`.
4. Provide an accurate validation handoff for the final BPMN. Local deployment and testing are recommended, not required.
5. Write the final output bundle to `/media/user/data/agenthle/business_finance/bpmn_category_governance_restructuring_l3/base/output`.

## Runtime Notes
- Flowable 6.5.0 runs as a local service that starts with the machine; its REST API is at `http://localhost:8080/flowable-task/process-api/`, credentials `admin` / `test`. It keeps its data in memory and runs under its own account, so you cannot stop or restart it; if it stops, it restarts by itself with an empty database (allow about a minute). Its log is `/var/log/flowable/flowable.log`. There is no Docker and no network.
- For local runtime testing, you may set role assignee variables to `admin` or use distinct identities as in verification.
- Ensure every gateway or assignee expression only references variables that already exist
- Keep new manual work as `userTask` nodes and use `${...}` expressions for gateway logic

## Required Output Files
- `/media/user/data/agenthle/business_finance/bpmn_category_governance_restructuring_l3/base/output/modified_process.bpmn20.xml`
- `/media/user/data/agenthle/business_finance/bpmn_category_governance_restructuring_l3/base/output/structural_changes.json`
- `/media/user/data/agenthle/business_finance/bpmn_category_governance_restructuring_l3/base/output/business_rules_compliance.json`
- `/media/user/data/agenthle/business_finance/bpmn_category_governance_restructuring_l3/base/output/test_results.json`
- `/media/user/data/agenthle/business_finance/bpmn_category_governance_restructuring_l3/base/output/design_decisions.md`

You may also write `/media/user/data/agenthle/business_finance/bpmn_category_governance_restructuring_l3/base/output/deployment_log.json` as an optional diagnostic artifact.

## Validation Expectations
Your output must satisfy the structural topology, scenario, compliance, anti-gaming, data-flow, role-coupling, and design-decision requirements described in `task_prompt.md`. Invalid workflows, unauthorized roles, incomplete or contradictory evidence, and failed runtime checks score zero. Full credit requires every check to pass. The only proportional deductions are for localized missing task documentation and missing rule-priority labels: each missing item costs 0.01, capped at 0.05 per category. If at least a quarter of a category is missing, the submission scores zero. All substantive document checks remain mandatory.

An LLM Judge also reads the first 4,000 characters of each entry in `design_decisions.md`, `business_rules_compliance.json` and `structural_changes.json` and fails a document when a quarter or more of its entries are placeholders or boilerplate: design decisions must state the concrete choice made and concrete alternatives not chosen, rule entries must say how the cited elements enforce the rule, and modification entries must identify what changed (`task_prompt.md`, Compliance Artifact Rigor). Terse or debatable content passes; the Judge does not assess whether the design is right.

The evaluator deploys your BPMN to its own Flowable 6.5.0, verifies the deployed bytes and evaluates all 69 public scenarios (64 behavioural scenarios and 5 structural probes). It also checks execution feedback, floor failures, rejection, escalation authority and recovery or exhaustion. All cases must pass independently of your handoff.

Include all 69 public rows in `test_results.json`. Use Boolean `pass` only for scenarios or probes checked on the final file, and `null` for any not checked. Never invent tests, observations or deployment details. Use the counts and rate defined in `task_prompt.md`. Every Boolean must match independent verification. A partial or entirely untested handoff carries no penalty; it neither proves execution nor excuses a failed check.

The evaluated integration includes a controller providing the visit number and timeout tier; it does not assume that a timed-out chair submitted a form. Do not rely on values from a previous decision. The BPMN itself must enforce the bound and the decision routes.
- **Start.** Each scenario starts a new instance with these process variables: every role variable used as a `flowable:assignee` (`${mbTeamLead}`, ...) set to a distinct test identity for each role (you can still use `admin` for local REST testing); the scenario's `input_variables`; and, for every read-only (`writable="false"`) form property that is not an `out_*` property and has a `default`, that default, under the property's id, its id without `in_` and its `flowable:variable` binding. When the scenario's `input_variables` supply that variable, the scenario's value is used instead of the default. Defaults of writable properties are not start values. Any other variable a gateway reads must be initialised by your model without overwriting a value the instance started with.
- **Tasks** are completed one at a time, oldest first. A completion submits the scenario's `task_outputs` entry for that task ID (a list gives one entry per visit of a repeated task) under the names given, and also under every writable form property of the task whose id or `flowable:variable` binding matches one of those names (ignoring `in_`/`out_` prefixes, case and separators). Each completion of `team_joint_mature_plan_preparation` also sets `jointPlanAttempt` to the visit number (1, 2, 3).
- **Defaults.** Besides the scenario's values, these are assigned to matching writable form properties: `team_executes_plan` reports `out_execution_report="completed"` and `out_execution_needs_replan=false`; a campaign-cadence closeout task acknowledges `out_cycle_closed=true`; `brand_risk_reassessment_task` writes the scenario's `brandRiskReassessed` value into a writable `complianceHandled` property; tasks of the original process complete with their original outputs, and `logistics_capacity_confirmation` reports `out_capacity_ok` alternately true and false from one scenario to the next.
- **No guessing.** If a task's writable output feeds the next gateway and neither the scenario, the defaults above nor an existing process variable supplies it, the scenario fails.
- **Timer scenarios** (`timer_expedited`): on the visit that times out, the replay controller sets the current `escalationTier` to critical (including matching form bindings), even after an earlier minor decision. It does not submit a chair decision or rationale. Then the interrupting PT48H timer boundary event on that task fires instead of the task completing (other timers on it, such as a reminder, are not fired).
- **A scenario passes** when the instance completes through its own end events (a terminate end event at `main_end` or `escalation_final_end` is fine) at the expected end event and not the other one, and: `team_drafts_initial_plan` completed; in `main_end` runs `team_executes_plan` and `logistics_capacity_confirmation` completed; `team_joint_mature_plan_preparation` completed at most 3 times; the timer fired when the scenario asks for it; in a compliance crisis `compliance_subprocess` ran exactly once and `brand_risk_reassessment_task` completed inside it before any unified decision, except that an instance starting with `complianceHandled = true` runs neither the sub-process nor its tasks; with the peer owner unavailable no task assigned to a `peerCategoryOwner` role completed; and in a kill-switch scenario (`compare_with`), some tasks of the compared scenario no longer run and nothing else changes: each task that no longer runs must be gated by that switch alone — reached through exactly one outgoing flow of an exclusive gateway whose conditions read that switch and no other switch (paths counted up to the gateway itself or the parallel review join) — and must not be named (by name or ID) for another review topic (ad ratio, A/B test, free trial, new merchant, review-based promotion).
- **Milestones.** Reach the required outcome on the specified attempt, not just the right end event. Failed floors or ordinary minor rejections require a revised plan until the bound. Execute only after a fresh approval for that plan; on expiry the expedited decision replaces the chair decision. Execution feedback must trigger the corresponding replan or exhaustion. A senior veto can terminate or enter bounded retry but never authorizes execution. Complete both crisis operations; once signalled, resume planning only after resolution. Independent branches need no particular completion order. Run the enabled peer topics when the peer is available.
- **Probes.** The five structural probes check the anti-gaming rules on your BPMN.
- **No code in the model.** The evaluator runs only process models without code: no service, script, business-rule or send tasks, no call activities, no listeners or fields with a Java class, delegate expression or script. Expressions may read and compare process variables, call `getVariable`, `setVariable`, `hasVariable` and `removeVariable` (and their `Local` forms) on `execution` or `task`, and use Flowable's `variables:` / `vars:` / `var:` functions; any other method call, property access (`a.b`) or indexing makes the model score 0. This holds for every `${...}` and `#{...}` in the file, documentation included (Flowable evaluates a user task's documentation as an expression), and an expression runs to its closing brace outside string literals.

## Coordination and Artifact Contract
- Merchant readiness and campaign cadence may be separate user tasks or one coordination user task explicitly describing both responsibilities. Execution, coordination, and key decision must still belong to three distinct roles.
- Identify coordination duties on the tasks that actually perform them before the unified decision, by their names, IDs, outputs or documentation. Cross-references in drafting, decision, peer-review or closeout tasks do not make those tasks the coordinators. Renaming a coordination task or combining the two duties does not change its authorization requirements.
- The a50 no-shadow-task rule also permits required domain work: ad-ratio, A/B-test, free-trial, new-merchant, review-based-promotion, merchant-readiness, campaign-cadence, and merchant-admission tasks. These tasks need not use the scenario manifest's task IDs. Their names, IDs, or documentation must identify the responsibility; spaces, hyphens, and underscores are equivalent separators. Other user tasks must be required IDs or covered by the supplied scenario manifest.
- The 18 design-decision sections may use the documented `chosen_approach`, `rejected_alternatives`, `rationale`, and `trade-off` labels or their spaced Markdown equivalents. Each still requires a nonempty choice, two distinct rejected alternatives, a valid rule citation in the rationale, and a nonempty trade-off; the choice and the alternatives must be concrete designs, not placeholders.

## Data Flow Rule
Use nonempty assignees from the assignment matrix. Declare typed writable task outputs for all plan indicators used in routing and the decision, status and feedback fields in `task_prompt.md`. A field writes its variable binding, or its ID when unbound. Fixture injection alone does not provide these interfaces.

Every `out_*` variable that a gateway condition reads must be produced: declared as a writable `out_*` form property on some task, or supplied by the scenario manifest as a task output. Outputs that no gateway reads, such as `out_rationale`, are allowed.

## Important Constraints
- Do not modify the staged input files
- Keep successful exception handling paths rejoined into the main workflow
- Send last-resort escalation, an exhausted planning loop and an unresolved compliance crisis to the separate terminal end event `escalation_final_end`
- Keep the JSON artifacts consistent with the BPMN you actually produced

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
