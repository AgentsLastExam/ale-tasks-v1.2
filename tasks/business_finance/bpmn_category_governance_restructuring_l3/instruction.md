You are working on a Linux VM with Docker, Docker Compose, Python, and curl available.

## Your Task
Redesign Z Global's Maternal & Baby category governance workflow in Flowable BPMN 6.5.0 so it handles a compound organizational disruption:
1. the M&B category owner vacancy immediately before a promotion cycle
2. temporary Beauty peer-owner unavailability
3. a regulator-triggered emergency delisting and brand-risk reassessment
4. a hard 48-hour senior-lead decision SLA

## Visible Inputs
- task prompt: `/home/user/bpmn_category_governance_restructuring_l3/base/input/task_prompt.md`
- starter project directory: `/home/user/bpmn_category_governance_restructuring_l3/base/input/starter_project`
- original BPMN: `/home/user/bpmn_category_governance_restructuring_l3/base/input/starter_project/original_process.bpmn20.xml`
- disruption scenario: `/home/user/bpmn_category_governance_restructuring_l3/base/input/starter_project/disruption_scenario_L3.md`
- business rules: `/home/user/bpmn_category_governance_restructuring_l3/base/input/starter_project/business_rules_L3.md`
- org hierarchy: `/home/user/bpmn_category_governance_restructuring_l3/base/input/starter_project/org_hierarchy.json`
- scenario suite: `/home/user/bpmn_category_governance_restructuring_l3/base/input/starter_project/test_scenarios_L3.json`
- stakeholder artifacts: `/home/user/bpmn_category_governance_restructuring_l3/base/input/starter_project/stakeholder_artifacts`
- Flowable stack file: `/home/user/bpmn_category_governance_restructuring_l3/base/input/starter_project/docker-compose.yml`
- original diagram: `/home/user/bpmn_category_governance_restructuring_l3/base/input/starter_project/original_process_diagram.png`

## What You Must Do
1. Read the staged task materials.
2. Modify the BPMN while preserving original anchored elements and IDs.
3. Use process definition key `zMBCategoryGovernance_modified_L3`.
4. Start or reuse the local Flowable stack from `/home/user/bpmn_category_governance_restructuring_l3/base/input/starter_project/docker-compose.yml`.
5. Deploy the modified BPMN and validate it against the provided scenario definitions.
6. Write the final output bundle to `/home/user/bpmn_category_governance_restructuring_l3/base/output`.

## Runtime Notes
- Flowable REST API base URL: `http://localhost:8080/flowable-task/process-api/`
- Flowable credentials: `admin` / `test`
- For runtime testing, set role assignee variables to `admin`
- Ensure every gateway or assignee expression only references variables that already exist
- Keep new manual work as `userTask` nodes and use `$${...}` expressions for gateway logic

## Required Output Files
- `/home/user/bpmn_category_governance_restructuring_l3/base/output/modified_process.bpmn20.xml`
- `/home/user/bpmn_category_governance_restructuring_l3/base/output/structural_changes.json`
- `/home/user/bpmn_category_governance_restructuring_l3/base/output/business_rules_compliance.json`
- `/home/user/bpmn_category_governance_restructuring_l3/base/output/test_results.json`
- `/home/user/bpmn_category_governance_restructuring_l3/base/output/design_decisions.md`

You may also write `/home/user/bpmn_category_governance_restructuring_l3/base/output/deployment_log.json` as an optional diagnostic artifact.

## Validation Expectations
Your output must satisfy the structural topology, scenario-summary, compliance, anti-gaming, data-flow, role-coupling, and design-decision requirements described in `/home/user/bpmn_category_governance_restructuring_l3/base/input/task_prompt.md`.

Deploy your exact BPMN and exercise the supplied scenarios. Record the observed results in `test_results.json`.

Scenario inputs and task outputs take precedence over ordinary manual-completion defaults. Unless a scenario explicitly requests additional execution feedback, execution produces `out_execution_report="completed"` and `out_execution_needs_replan=false`; a campaign-cadence closeout acknowledges `out_cycle_closed=true`. A compliance-handled acknowledgement follows the scenario's `brandRiskReassessed` outcome when that task completes. These values are assigned only to declared writable form properties, accepting `in_`/`out_` naming variants and explicit Flowable `variable` bindings. Task IDs may differ except for anchored IDs. Other unspecified routing decisions are not guessed from your gateway conditions.

## Coordination and Artifact Contract
- Merchant readiness and campaign cadence may be separate user tasks or one coordination user task explicitly describing both responsibilities. Execution, coordination, and key decision must still belong to three distinct roles.
- The a50 no-shadow-task rule also permits required domain work: ad-ratio, A/B-test, free-trial, new-merchant, review-based-promotion, merchant-readiness, campaign-cadence, and merchant-admission tasks. These tasks need not use the scenario manifest's task IDs. Their names, IDs, or documentation must identify the responsibility; spaces, hyphens, and underscores are equivalent separators. Other user tasks must be anchored or covered by the supplied scenario manifest.
- The 18 design-decision sections may use the documented `chosen_approach`, `rejected_alternatives`, `rationale`, and `trade-off` labels or their spaced Markdown equivalents. Each still requires a nonempty choice, two distinct rejected alternatives, a valid rule citation in the rationale, and a nonempty trade-off.

## Data Flow Topology Rule
Every new task's `in_*` form property must have a matching `out_*` producer on a **topological predecessor** in the sequence-flow graph. The evaluator traces BFS paths, not Flowable's global variable scope.

## Important Constraints
- Do not modify the staged input files
- Keep successful exception handling paths rejoined into the main workflow
- Send last-resort escalation to a separate terminal end event
- Keep the JSON artifacts consistent with the BPMN you actually produced
