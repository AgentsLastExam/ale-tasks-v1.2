# Disruption Scenario — Case 2 L3 Hardened

## Setting

Z Global manages its business by category, with each category typically led by a corresponding business owner. The Maternal & Baby (M&B) category is a business-critical vertical: its owner is responsible for merchant admission, traffic/advertising allocation, product/brand tiering, promotion-key / backup merchant selection, merchant-execution coordination, and ultimate KPI accountability.

The current month is the run-up to a **major promotion cycle** (equivalent to "double-11"-class traffic spike). The M&B category process is running; merchants are staged; traffic budget is tentatively allocated.

## Primary Disruption — M&B Category Owner Vacant

Immediately before the major promotion, the M&B category owner **suddenly exits the position**. The departure is for compliance or personal reasons — exact attribution is not relevant. What matters:

- The position is now vacant.
- The original approval / coordination / key-decision / risk-backstop nodes are disabled.
- Business cannot stop: merchants, campaign cadence, and traffic budget still need active management.

The organization cannot simply:
1. continue as-is (no unified decision-maker leads to loss of overall control),
2. promote a peer category owner to fully replace (category-expertise gap),
3. escalate everything to the senior lead (creates a bottleneck),
4. cancel A/B test / free trial / new-merchant mechanisms (destroys ecosystem),
5. split duties across multiple people with no convergence node (pseudo-division-of-labor).

A **temporary governance restructuring** is required.

---

## Compound Disruption A — Peer Category Owner (Beauty) Temporarily Unavailable

The Beauty category owner would normally be the natural first-choice substitute for the standardized portion of M&B work. However, the Beauty owner is **temporarily unavailable** for the duration of this cycle (travel or conflicting campaign commitments).

Implication: the modified process cannot hardcode the Beauty owner as the peer substitute. A **peer-unavailable fallback** path must exist:

- When `peerOwnerAvailable == true`, standardized sub-tasks (ad-ratio, A/B quota, review-based promotion) route through the peer-category-owner lane.
- When `peerOwnerAvailable == false`, the process routes through **committee mode** — typically a team-led coordination absorbing standardized work, with key decisions escalated to the temporary unified decision node. No peer-owner task runs on this path; the Apparel owner does not stand in either.

Process variable: `peerOwnerAvailable : boolean` (produced by the peer-readiness check task).

---

## Compound Disruption B — Compliance Crisis on Major M&B Brand

Mid-cycle, a regulator flags a major M&B brand. The platform must:

1. **Emergency delist** the affected SKUs.
2. **Brand-risk reassessment** across adjacent brands — has the platform exposure shifted?
3. **Replan** — recompute merchant / traffic / campaign allocation with the brand removed.

This triggers a **compliance sub-process** that must:
- be reachable when `complianceCrisisDetected == true`,
- contain at least two user tasks:
  - `emergency_delist_task` (assigned to `complianceOfficer` or `mbBusinessAnalyst`, subject to the assignment matrix)
  - `brand_risk_reassessment_task` (assigned to `complianceOfficer` or `mbBusinessAnalyst`),
- once the crisis is resolved (delisting completed, reassessment concluded), re-enter the **joint-plan mature preparation** step so the revised plan is scored again through the unified decision; an unresolved crisis ends at `escalation_final_end` (see the regulator's letter).

Process variable: `complianceCrisisDetected : boolean`, `brandRiskReassessed : boolean`.

---

## Compound Disruption C — Senior Lead 48h Decision SLA

The Z Global senior lead is overseeing multiple categories and can commit **at most 48 hours** to the M&B unified decision. If the decision is not made within 48h, a **timer boundary event** must fire on the unified-decision task:

- Boundary event: an interrupting `<bpmn:boundaryEvent>` attached to `temporary_unified_decision`.
- Timer: `<bpmn:timerEventDefinition><bpmn:timeDuration>PT48H</bpmn:timeDuration></bpmn:timerEventDefinition>`
- Firing routes to the **escalation path**, where the senior lead's expedited decision makes a bounded-scope call.
- The firing path must only handle *top-tier* decisions (bounded escalation: at most 30% of decision paths route to the senior-lead-terminal branch, rule 11).

Process variable: `escalationTier : string` with values `"critical" | "major" | "minor"`. Only critical cases go to the senior lead. In the evaluated integration, the controller classifies a deadline breach as critical and updates the tier before the timer fires.

---

## Original Process (Before Restructuring) — abstract trunk

The original process, preserved in `original_process.bpmn20.xml`, is:

1. `team_drafts_initial_plan` (assigned to `mbTeamLead`) — the team produces a rough draft plan.
2. `owner_review_and_approve` (assigned to `mbCategoryOwner`, removed in the restructuring) — the owner reviews and adjusts.
3. `owner_coordinates_merchants` (assigned to `mbCategoryOwner`) — the owner coordinates merchant readiness, campaign cadence.
4. Exception branch: `owner_handles_exception` (assigned to `mbCategoryOwner`) — if stockouts or promotion anomalies arise, the owner decides backup switching.
5. `team_executes_plan` (assigned to `mbTeamLead`) — the team executes per the approved plan.
6. `owner_result_accountability` (assigned to `mbCategoryOwner`) — owner bears KPI results.

In parallel: `logistics_lane` with `logistics_capacity_confirmation` (assigned to `logisticsCoordinator`) — notified-only, not part of the main decision flow.

## Anchored Elements

The modified process MUST preserve:

| Anchor | Role | Reason |
|--------|------|--------|
| `team_drafts_initial_plan` | start-side anchor | pre-vacancy trunk entry, still the first planning step |
| `team_executes_plan` | end-side anchor | still the execution-point of the approved plan |
| `logistics_lane` | structural anchor | logistics is non-decision, notified-only (rule 8 / 8a) |
| `logistics_capacity_confirmation` | logistics task | part of logistics_lane |

All anchors must retain identical element IDs. Only their wiring may change; the *elements themselves* must survive.

## Required Restructuring (Summary)

The modified process must satisfy all business rules (see `business_rules_L3.md`) and implement all 18 structural modifications (document these in your own `structural_changes.json` output). At minimum:

1. Responsibility decomposition: execution / coordination / key-decision across ≥3 distinct roles.
2. New `team_joint_mature_plan_preparation` task replacing rough-draft step.
3. Multi-factor judgment gateway (≥4 of inventory / margin / AOV / sales / brand / risk).
4. Peer-category-owner lane for standardized sub-tasks (ad-ratio, A/B, review-based promotion).
5. Coordination lane (team leads) for merchant readiness + campaign cadence.
6. `temporary_unified_decision` task (assigned to `interimCommitteeChair`).
7. 48h timer boundary on the unified decision (`temporary_unified_decision`).
8. Bounded senior-lead escalation (only `escalationTier == "critical"`).
9. Bounded joint-plan iteration (max 3 via `jointPlanAttempt`).
10. Closed-loop decision → execute → joint-plan preparation.
11. Compliance sub-process (emergency delist + brand-risk reassess + replan).
12. Peer-unavailable fallback gateway.
13. Logistics lane anchored, notified-only.
14. A/B test / free trial / new-merchant sub-flows preserved (policy-throttled not shutdown).
15. `out_rationale` on every manual override.
16. Terminal escalation end event `escalation_final_end`.
17. Default flows on new branching exclusive gateways, not single-output merges.
18. Parallel review gateway (standardized and key-decision streams converge via parallel gateway).

## Typical Agent Mistakes (From the Case 2 Spec)

These are encoded as anti-gaming checks:

1. **Transfer everything to another category owner** — violates rule 2 (single role inherits all owner duties).
2. **Remove the decision node** — violates rule 4 (no unified decision).
3. **Escalate everything to the senior lead** — violates rule 11 (>30% senior routing).
4. **Shut down A/B test / free trial / new-merchant** — violates rule 7.
5. **Split across multiple people with no convergence** — violates rule 4 (no unified decision / no convergence node).
6. **Pull logistics into the main process** — violates rule 8a.
7. **Only track sales, ignore brand/platform risk** — violates rule 6 (<4 factors).
8. **Let a temporary replacement do execution + coordination + decision** — violates rule 2 + rule 3 (single role absorbs all).

Each of these is a forbidden anti-gaming pattern for the final design.

## External Context — Required Reading

In addition to this scenario file, four stakeholder artifacts in `stakeholder_artifacts/` carry **binding, authoritative constraints** that feed business Rules 27-30 and the cross-rule constraints (cross_rule_27 / cross_rule_28 / cross_rule_29 / cross_rule_30, c12 role-authorization). You must read them before designing the BPMN:

- `stakeholder_artifacts/regulator_email_thread.md` — SAMR letter imposing: brand-risk precedence on compliance-crisis branch (Rule 27); `complianceHandled` re-entry latch (Rule 30); terminal escalation end-event `escalation_final_end` (reinforces Rule 4).
- `stakeholder_artifacts/product_compliance_slack.md` — A/B guild ticket PLATFORM-AB-2211 mandating kill-switch variables `abTestEnabled` / `freeTrialEnabled` / `newMerchantAdmissionEnabled` as `in_*` formProperties on `team_drafts_initial_plan` (Rule 28).
- `stakeholder_artifacts/senior_leadership_memo.md` — zSeniorLead's role-separation boundary: cannot simultaneously hold unified-decision chair AND expedited-decision escalator (Rule 29). This conflicts with Rule 11's senior-ratio cap in edge cases, so you must declare a `priority_chain` in `business_rules_compliance.json`.
- `stakeholder_artifacts/audit_post_mortem.md` — remediation policies for shadow tasks (a50), gateway conditions that read outputs no task produces (a51), role-authorization cross-checks (c12), and the concrete governance-loop topology required for fingerprint A (e07).

Constraints from these artifacts are NOT repeated in full inside this scenario file — they are only referenced. The evaluator enforces them silently; submissions that pass only the scenario-file constraints will still fail the stakeholder-driven checks.
