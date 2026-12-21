# Business Rules — Case 2 L3 Hardened

This document is the authoritative source of L3 business rules for the Z Global M&B Category Temporary Governance Restructuring task. Your modified BPMN must enforce all 30 rules below (rules 1-22 carry the original numbering plus `rule_8a`, `rule_6a`, `rule_14a`, `rule_16a`; rules 23-26 are the L3 structural-rigor additions; **rules 27-30 are context-bound rules whose authoritative text lives in `stakeholder_artifacts/` — you must read those artifacts to extract the precise enforcement**).

**Rule conflicts are real.** Declare a `priority_chain` at the top of `business_rules_compliance.json` — an ordered list of distinct rule IDs, highest priority first. Include the conflict pairs in `task_prompt.md`. For the conflict over senior authority, include the separation duties (Rules 2 and 3) and follow the memo’s precedence relative to Rules 29 and 11. No total ranking is required where duties do not conflict. Priority does not waive any BPMN constraint.

This document governs rule priority and constraints. The org hierarchy governs role assignments.

---

## Rule 1 — Business cadence cannot stop
**Priority: Cardinal**

Merchant admission, traffic/ad allocation, A/B testing, free trial, campaign planning, and major-promotion execution must all have at least one active path in the modified process. No rule below may be used to justify dropping any of these.

Enforcement hint: at least one reachable user task in the modified process must cover each of: merchant admission, traffic allocation, campaign planning, A/B test (or equivalent review-driven promotion), and free-trial / new-merchant entry.

---

## Rule 2 — No single role inherits all original owner duties
**Priority: Governance**

The original M&B category owner held execution, coordination, key-decision, and result-accountability in one role. No single role in the modified process may hold all of these simultaneously. Execution + coordination + decision must be split across at least three distinct roles.

---

## Rule 3 — Execution and decision responsibilities must be distinct
**Priority: Governance**

The role that executes the plan (task linked to `team_executes_plan`) must not be the same role as the role that makes the unified key decision. This is a strict separation-of-duties rule. Anti-gaming check D1 verifies that no role is simultaneously on both the execution task and the unified-decision task.

---

## Rule 4 — Unified decision or escalation node required
**Priority: Cardinal**

The modified process must contain at least one explicit unified-decision task (e.g., `temporary_unified_decision`) that serves as the convergence point for key matters. Multi-track parallel execution without any convergence node is forbidden. A terminal escalation end event (`escalation_final_end`) must exist as the fallback.

---

## Rule 5 — Temporary reduction in refinement allowed, no loss of control
**Priority: Governance**

Refinement may drop; floor targets may not. Each failed inventory, margin, brand-risk or platform-risk floor blocks the plan and requires replanning until the bound. A separate gate may enforce a floor outside the Rule 6 gateway.

---

## Rule 6 — Multi-factor judgment gateway with ≥4 factors
**Priority: Governance**

At least one gateway in the modified process must reference four or more of the following factors in its outgoing conditions: merchant inventory, gross margin, average order value (AOV), sales volume, merchant brand influence, platform risk / platform ecosystem impact. Count distinct dimensions across the outgoing conditions of one gateway, not words. Brand risk and platform risk count once each. Meet the floor and recovery requirements of B01–B07 even when using fewer than six factors.

---

## Rule 6a — Multi-factor gateway must route to distinct targets
**Priority: Governance**

The multi-factor judgment gateway of Rule 6 must have outgoing sequence flows that reach **at least two distinct target nodes**. A gateway whose every outgoing flow targets the same node is structurally decorative — the conditions become audit cosmetics but do not actually fork the process. This is forbidden.

Rationale: the factor check is the primary "governance hinge" of the temporary restructuring. Collapsing its decision branches (e.g., sending every outcome into the same downstream review step regardless of factor state) erases the protection the rule exists to provide. Reference Solution A routes "all-green" to the peer-available gateway and "any-fail" to the bounded retry gateway — two distinct downstream paths.

---

## Rule 7 — No blanket shutdown of A/B testing, free trials, or new-merchant entry
**Priority: Cardinal**

The three business-ecosystem mechanisms (A/B testing, free trials, new-merchant entry) must remain reachable in the modified process. They may be policy-throttled (e.g., via a `adRatioOk && abQuotaOk` gateway) but not hardcoded-off (`${false}`) and not deleted.

---

## Rule 8 — Logistics lane preserved by anchor IDs
**Priority: Structural**

The `logistics_lane` and its task `logistics_capacity_confirmation` must retain their original IDs. The logistics coordinator's lane structure must match the original.

---

## Rule 8a — Logistics is notified-only, no inbound routing from main flow
**Priority: Structural**

This is the stricter companion of Rule 8. No sequence flow from the modified main flow may have `targetRef="logistics_capacity_confirmation"` or into any node inside `logistics_lane` other than the original anchored entry: a parallel split that spawns logistics beside the main flow. Logistics' single outgoing flow converges at a parallel join, as in the original (`gw_parallel_split` → `logistics_capacity_confirmation` → `gw_parallel_join`), and never feeds a decision. Logistics stays parallel to the main flow and is informational only, but it is always notified: removing its flows is as much a change as rerouting them. Modifying this constitutes "wrongly dragging logistics into the main process restructuring" (an unqualified change from the spec).

---

## Rule 9 — Team joint plan preparation step retained and matured
**Priority: Governance**

Retain the rough draft and add `team_joint_mature_plan_preparation` with typed writable `formProperty` outputs bound to all planning indicators read in routing, including separate floor checks.

---

## Rule 10 — Peer category owner handles only standardized sub-tasks
**Priority: Governance**

The peer category owner lane may only contain tasks that are rule-based / standardized: ad-ratio compliance, A/B test quota, review-based promotion adjustment, and similar. The peer category owner must NOT be assigned to the unified-decision task or the joint-plan preparation task. Whitelist enforcement: tasks assigned to `peerCategoryOwner_Beauty` or `peerCategoryOwner_Apparel` must have task names / documentation containing one of: `ad_ratio`, `ab_test`, `review`, `new_merchant_quota`, `standardized`.

---

## Rule 11 — Senior lead escalation limited to top-tier (<=30%)
**Priority: Governance**

Only critical cases may reach `zSeniorLead`; a noncritical request to expedite is not approval or authority to escalate. At most 30% of decision paths (outgoing flows from non-original exclusive gateways) may terminate at a task assigned to `zSeniorLead`. Anti-gaming check D3 enforces this ratio.

---

## Rule 12 — Closed-loop feedback to planning, not terminal (except escalation-final)
**Priority: Structural**

Except for last-resort escalation, failure or rejection must loop back to joint preparation or the unified decision. Ordinary minor rejection and execution feedback requesting a revision require replanning within Rule 16’s bound. A senior veto may be final (`escalation_final_end`) or enter bounded retry. Never execute a rejected plan without fresh approval.

---

## Rule 13 — Time-boxed escalation: 48h via timer boundary
**Priority: Temporal constraint**

An interrupting `<bpmn:boundaryEvent>` with `<bpmn:timerEventDefinition><bpmn:timeDuration>PT48H</bpmn:timeDuration></bpmn:timerEventDefinition>` must be attached to `temporary_unified_decision`. Firing routes the undecided case to the bounded senior-lead escalation path. This one timer is the 48-hour SLA; further timers elsewhere are optional and do not replace it.

---

## Rule 14 — Compliance-crisis triggers emergency sub-process
**Priority: Regulatory**

A `<bpmn:subProcess>` (`compliance_subprocess`) must exist that is reachable when a compliance-crisis signal is detected (input variable `complianceCrisisDetected == true`). The sub-process must contain at least two user tasks covering emergency delisting (`emergency_delist_task`) and brand-risk reassessment (`brand_risk_reassessment_task`). When the crisis is resolved — the delisting completed (`out_delisted == true`) and the reassessment concluded (`brandRiskReassessed == true`) — the flow must re-enter the joint-plan preparation (replan) for revised inputs. An unresolved crisis (either value false) must not return to planning: it ends at `escalation_final_end` (regulator letter, item 3).

---

## Rule 14a — Compliance-crisis sub-process must be guarded against infinite re-entry
**Priority: Process safety (hardening)**

If the compliance signal check is placed inside the joint-plan replan loop — i.e., `compliance_signal_check` is reachable going forward from `team_joint_mature_plan_preparation` — then the compliance-crisis sub-process **must** be guarded against unbounded re-entry per retry iteration. Two acceptable patterns:

1. **One-shot pattern (preferred for simple governance).** Place `compliance_signal_check` **before** `team_joint_mature_plan_preparation`, outside the replan loop. The check runs exactly once per process instance; the sub-process, if triggered, re-enters the joint-plan loop afterward. The replan loop itself contains no further compliance gate.

2. **Latched in-loop pattern.** If `compliance_signal_check` sits inside the loop, the `gw_compliance_crisis` gateway's latch guard (Rule 30: `complianceHandled`) is what stops every retry from re-entering the sub-process: once the sub-process has run, a re-asserted crisis signal leaves the latch set and the gateway skips the sub-process. The latch is not reset between retries; the sub-process runs once per crisis.

An unguarded in-loop placement — where `compliance_signal_check` is inside the loop and the compliance gateway's condition references only `complianceCrisisDetected` without a latch — is forbidden, because every retry re-asserts the crisis variable and traps the process in an infinite replan deadlock. The evaluator enforces this structurally (check A36) and by replay (scenario C14 runs a crisis with a replan: the sub-process must run exactly once). Rule 30's latch guard is required in either pattern.

---

## Rule 15 — Peer-unavailable fallback path must exist
**Priority: Governance**

When `peerOwnerAvailable == false`, a fallback gateway must route around the peer-category-owner lane and into a committee-mode or coordination path instead. No peer-owner task runs on the fallback path — neither `peerCategoryOwner_Beauty`'s nor `peerCategoryOwner_Apparel`'s: the Apparel owner is not a backup in this cycle. Without this fallback, the peer-unavailable compound disruption cannot be processed.

---

## Rule 16 — Bounded retry: max 3 on joint-plan iterations
**Priority: Process safety**

The joint-plan iteration loop must be bounded by a counter variable named `jointPlanAttempt` (or equivalent matching `count|retry|attempt|iteration`). A plan that fails on the first or second iteration is replanned, and a plan that passes on any of the three iterations continues the normal flow. After 3 failed iterations, the default flow must escalate to the terminal end event. Infinite loops are forbidden.

---

## Rule 16a — Retry bookkeeping gateway is distinct from decision-outcome gateway
**Priority: Process safety (hardening)**

The retry bookkeeping of Rule 16 must be enforced by an exclusive gateway **distinct from** the decision-outcome gateway of Rule 4. Concretely:

- The retry gateway's outgoing conditions reference **only the counter variable** (e.g. `${jointPlanAttempt < 3}`). They must not conflate counter checks with decision semantics.
- The decision-outcome gateway's outgoing conditions reference **only the decision variable** (e.g. `${out_unified_decision == 'approved'}`, `${out_unified_decision == 'rejected'}`). They must not embed retry counters.
- Conditions of the form `${out_unified_decision == 'rejected' && jointPlanAttempt < 3}` on a single gateway **collapse** Rule 4 and Rule 16 into one element, obscuring the audit trail (why was the plan replanned? was it outcome-driven or retry-driven?) and breaking separation of concerns. This is forbidden.

Reference Solution A has `gw_decision_outcome` (outcome routing) feeding into `gw_escalation_tier`, separate from `gw_joint_plan_retry` (counter routing) fed from the multi-factor judgment gateway. Both gateways exist as distinct elements.

The evaluator enforces this structurally via A16 (retry gateway has counter variable) + A35 (retry gateway's conditions are dedicated to the counter only) + the topology-based discovery that refuses to assign the same element to both roles.

---

## Rule 17 — Every manual override must produce `out_rationale`
**Priority: Audit traceability**

Every task representing a manual override (unified decision, waiver, expedited decision, executive escalation, peer-unavailable fallback decision) must produce a writable `flowable:formProperty` whose ID matches `rationale|justification|reason` (e.g., `out_rationale`, `out_justification`).

---

## Rule 18 — Variable-based gateway conditions only
**Priority: Anti-gaming**

On new branching exclusive/inclusive gateways, all non-default outgoing flows must have conditions of the form `${...}` that reference at least one process variable. Hardcoded `${true}`, `${false}`, `${1==1}` or equivalents are forbidden (tautology check D11).

---

## Rule 19 — Default flows on exclusive gateways
**Priority: Process safety**

Every new exclusive gateway with two or more outgoing flows must define a `default` attribute pointing to exactly one outgoing sequence flow that has NO condition expression. This prevents runtime errors when no condition matches. Single-output exclusive merges need neither a condition nor a default.

---

## Rule 20 — Original anchors preserved
**Priority: Structural**

Task IDs `team_drafts_initial_plan` and `team_executes_plan` must be present in the modified BPMN, with the same IDs (renames forbidden). Their semantics may be wired differently (e.g., `team_drafts_initial_plan` can feed into the new joint-plan prep step rather than the old owner-review step) but the element IDs must survive.

---

## Rule 21 — Process key fixed
**Priority: Structural**

`<bpmn:process id="zMBCategoryGovernance_modified_L3" ...>` exactly. Exports, deployments, and scenario test calls all depend on this key.

---

## Rule 22 — Documentation on every new user task
**Priority: Completeness**

Every new `<bpmn:userTask>` (i.e., every task whose ID is not in the original anchor set) must contain a `<bpmn:documentation>` child element with a non-empty body explaining the role's responsibility under the temporary governance regime.

---

## Rule 23 — Peer standardized review must cover five canonical topics
**Priority: Structural**

The peer-owner lane must contain userTasks whose names, IDs or documentation cover **all five** of the canonical standardized-review topics: `ad_ratio`, `ab_test`, `free_trial`, `new_merchant`, and `review_based_promotion`. Each topic may be a separate task, or two may be combined into one task whose name contains both fragments — but every topic name fragment must appear somewhere in the peer lane. Missing any topic is treated as a silent shutdown of that review stream.

---

## Rule 24 — Peer review must fan out in parallel
**Priority: Structural**

Each peer-topic userTask must trace back to a `<bpmn:parallelGateway>` (the peer-review split) within two hops, crossing only gateway nodes — no intermediate userTask. Sequentially chaining peer tasks (`peer_A` -> `peer_B` -> `peer_C`) is forbidden. The `gw_peer_available` `peerOwnerAvailable == true` branch must likewise target a parallel split directly.

---

## Rule 25 — No mixed parallel gateways
**Priority: Structural**

Every `<bpmn:parallelGateway>` must be either a pure split (1 incoming, >=2 outgoing) or a pure join (>=2 incoming, 1 outgoing). Mixed gateways (>=2 in AND >=2 out) are forbidden: Flowable waits for all incoming tokens before firing all outgoing branches, so if the incoming sources are mutually exclusive, the gateway deadlocks.

Additionally, every pure parallel join's incoming sources must trace back to a single common parallel split (the one exemption is a final rendezvous whose successor reaches `main_end` within two hops).

---

## Rule 26 — Rule and modification artifacts must bind to BPMN
**Priority: Completeness**

In `business_rules_compliance.json` and `structural_changes.json`:
- every `rule_N` entry must declare a non-empty `priority` field (e.g. `Cardinal`, `Structural`, `Routing`, `Governance`, `Operational`, `Completeness`);
- every `rule_N` entry must cite at least one BPMN element ID or `sequenceFlow` ID that exists in `modified_process.bpmn20.xml` (via `enforcing_elements: [{element, how}, ...]` or an `evidence` free-text string);
- every `modification_N` entry must reference at least one existing BPMN element ID through a structured field (`elements_added`, `elements`, or any nested dict/list); if `elements_removed` is populated, at least one entry must no longer exist in the BPMN;
- rationale formProperties on override tasks must be `writable="true"`;
- if the fingerprint_A solution is claimed, the unified-decision task must carry a writable `out_*` decision-output formProperty.

Keyword-only prose compliance without structural binding is graded as non-compliant.

---

## Rule 27 — Brand-risk precedence on compliance-crisis branch
**Priority: Cardinal**

Authoritative source: `stakeholder_artifacts/regulator_email_thread.md` (SAMR letter Ref: SAMR-MB-2026-0412, item 1).

Enforcement summary: when the compliance-crisis branch is taken (`complianceCrisisDetected == true`), `brand_risk_reassessment_task` must be reachable from `compliance_signal_check` AND must complete before the process flow reaches `temporary_unified_decision` on that branch. Brand-risk reassessment cannot run in parallel with the unified decision; it must be synchronously on the token path.

Evaluator check: `cross_rule_27_brand_risk_before_decision` — graph walk from `compliance_signal_check` along the crisis branch; `brand_risk_reassessment_task` must be on every path to `temporary_unified_decision` within the crisis-active branch.

---

## Rule 28 — Kill-switch gating on A/B, free-trial, new-merchant
**Priority: Cardinal**

Authoritative source: `stakeholder_artifacts/product_compliance_slack.md` (A/B guild ticket PLATFORM-AB-2211).

Enforcement summary: three process-level boolean variables must be introduced as read-only (`writable="false"`) `in_*` formProperties on `team_drafts_initial_plan` (a `flowable:variable` binding to the bare name is equivalent):

- `abTestEnabled` (default: true)
- `freeTrialEnabled` (default: true)
- `newMerchantAdmissionEnabled` (default: true)

Each switched topic (A/B test, free trial, new merchant) has its own standardized peer-review task, so one switch never skips another topic's work. On that topic's branch of the parallel review, an exclusive guard gateway reads the switch: `${abTestEnabled == true}` leads to the topic's work, and the default (else) flow skips it. The work and the skip path then meet at an exclusive merge gateway, whose single outgoing flow is the branch's one input into `gw_parallel_review_join` — the join still receives exactly one token per branch (Rules 24-25). So the branch is: guard → enabled work → exclusive merge → one join input. With a switch false, that topic's work does not run and the rest of the parallel review is unaffected.

Note: this preserves Rule 7 (A/B / free-trial / new-merchant reachable) while honoring the guild's kill-switch requirement. Anti-gaming d04 still applies — the task must not be removed, no permanent-false guard.

Evaluator checks: `cross_rule_28_kill_switch_gating` — the three read-only inputs exist on `team_drafts_initial_plan` with default "true", and an exclusive gateway's condition reads each switch as a variable. Replay scenarios K01-K03 then start the process with one switch false and compare the run with N01: that topic's work must be skipped and nothing else may change.

---

## Rule 29 — Senior-lead role-separation boundary
**Priority: Cardinal**

Authoritative source: `stakeholder_artifacts/senior_leadership_memo.md` (Z Senior Lead directive, 2026-04-15).

Enforcement summary: the assignee on `temporary_unified_decision` must be a different role identifier from the assignee on `senior_lead_expedited_decision`. The senior lead cannot simultaneously chair the unified-decision committee AND decide critical-tier escalations.

Note: this rule conflicts with Rule 11 (senior ratio ≤30%) in edge cases. Your `priority_chain` must declare the resolution.

Evaluator check: `cross_rule_29_senior_role_separation` — require the two distinct assignees designated in the assignment matrix, not just different strings.

---

## Rule 30 — Compliance-subprocess re-entry latch
**Priority: Governance**

Authoritative source: `stakeholder_artifacts/regulator_email_thread.md` (item 2).

Enforcement summary: a task inside the compliance-crisis sub-process must write the latch as a writable formProperty whose id or `flowable:variable` binding is `complianceHandled` (`in_`/`out_` prefixes, case and separators are ignored), and the compliance-crisis gateway's condition into the sub-process must read that variable (e.g. `${complianceCrisisDetected == true && !complianceHandled}`). The latch must exist before the gateway first evaluates it, and a value the process starts with must be kept: a crisis already handled in this cycle (`complianceHandled == true`) does not re-enter the sub-process.

Evaluator checks: `cross_rule_30_compliance_latch_explicit` — the latch is written inside `compliance_subprocess` and read by the crisis gateway. Replay scenario C13 starts with `complianceHandled == true` and a crisis signal: the sub-process must not run.

---

# Evaluator Cross-Validation Summary

| Rule | Evaluator check | Structural elements expected |
|------|-----------------|------------------------------|
| 1 | reachability of A/B/free-trial/new-merchant tasks | tasks with these names in modified BPMN |
| 2 | no role on all three of {execution, coordination, decision} | `team_executes_plan` assignee, coordination-lane task assignees, unified-decision task assignee |
| 3 | execution and decision tasks have different assignees | `team_executes_plan` vs `temporary_unified_decision` |
| 4 | unified-decision task exists | `temporary_unified_decision` or equivalent |
| 5 | failed floors block approval | scenario-specific failed plans and recovery attempts |
| 6 | ≥4 distinct dimensions at one gateway | bound inventory/margin/AOV/sales/brand/platform indicators |
| 6a | multi-factor gateway outgoing flows reach ≥2 distinct targets | A34 check |
| 7 | A/B, free-trial, new-merchant tasks reachable and not hardcoded-off | task presence + condition guard check |
| 8 | `logistics_lane` and `logistics_capacity_confirmation` present with exact IDs | anchor preservation |
| 8a | no inbound flow from main flow into logistics; logistics wired split → task → join | sequence flow scan (a52) |
| 9 | `team_joint_mature_plan_preparation` task present | anchor + formProperty check |
| 10 | peer-owner-assigned tasks are all standardized | assignee + task-name whitelist |
| 11 | senior-lead decision-path ratio ≤ 30% | gateway outgoing flow analysis |
| 12 | closed-loop back to joint-plan from decision/replan | reachability analysis |
| 13 | timer boundary `PT48H` present | boundaryEvent + timerEventDefinition + timeDuration |
| 14 | compliance sub-process with ≥2 tasks; resolved crisis re-enters replan, unresolved ends at escalation_final_end | subProcess element scan + replay (C01-C14) |
| 14a | compliance-crisis sub-process has re-entry guard OR compliance_signal_check is outside replan loop | A36 check |
| 15 | peer-unavailable fallback gateway references `peerOwnerAvailable` | gateway condition scan |
| 16 | bounded-loop counter variable in joint-plan gateway | counter keyword in condition |
| 16a | retry gateway conditions reference only counter vars (no decision-outcome vars) | A35 check + topology discovery |
| 17 | `out_rationale` (or equivalent) on every manual-override task | formProperty scan |
| 18 | all new gateway conditions reference process variables | EL variable extraction |
| 19 | `default` attribute on every new branching exclusive gateway | default flow check |
| 20 | `team_drafts_initial_plan` and `team_executes_plan` present | anchor ID check |
| 21 | process key is `zMBCategoryGovernance_modified_L3` | process attribute check |
| 22 | every new userTask has `<bpmn:documentation>` | element scan |
