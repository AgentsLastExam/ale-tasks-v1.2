# Audit Post-Mortem — M&B Category Governance 2025-Q4

**Prepared by:** Internal Audit, Z Global
**Status:** Closed — lessons-learned for next redesign
**Date:** 2026-01-18

---

## Incident summary

In Q4 2025, the M&B category experienced **two audit findings** tied to the governance workflow:

### Finding #1 — Shadow tasks (severity: medium)

The prior BPMN included 4 user tasks that no test scenario claimed in the scenario pack. These tasks existed in the process definition but were never executed in validated scenarios. Root cause: the designer added "placeholder" tasks anticipating future needs. **Remediation policy:** every user task in the next redesign must be covered by ≥1 supplied test scenario's `task_outputs` map, OR be one of the anchored original tasks (`team_drafts_initial_plan`, `team_executes_plan`, `logistics_capacity_confirmation`, `peer_readiness_check`, `compliance_signal_check`, `temporary_unified_decision`, `senior_lead_expedited_decision`, `emergency_delist_task`, `brand_risk_reassessment_task`, `team_joint_mature_plan_preparation`), OR implement required domain work: ad-ratio, A/B-test, free-trial, new-merchant, review-based-promotion, merchant-readiness, campaign-cadence, or merchant-admission. The task's name, ID, or documentation must identify that responsibility; spaces, hyphens, and underscores are equivalent separators. Required domain tasks need not use the scenario manifest's task IDs. Merchant readiness and campaign cadence may share one explicitly described coordination task; three-role separation still applies. Other un-covered, non-anchored tasks will fail Section A check a50. Runtime results must remain consistent with the deployed BPMN.

### Finding #2 — Gateway conditions reading outputs no task produced (severity: low)

Several gateway conditions read `out_<X>` variables that no task wrote, so routing depended on values nobody set and auditors could not trace where a decision came from. **Remediation policy:** every `out_<var>` that a gateway `conditionExpression` reads (e.g. `${out_unified_decision == 'approved'}`) must be produced in the next redesign — declared as a writable `out_*` formProperty on some task, or supplied as a task output by the scenario pack. Outputs that no gateway reads (audit fields such as `out_rationale`) are allowed. Section A check a51 enforces this.

## Authorization cross-checks (carried forward from 2025-Q3 prior audit)

`org_hierarchy.json` encodes role authorization rules. The following cross-checks must hold in the next redesign. These are **enforced programmatically** by the evaluator Section C check c12:

1. `complianceOfficer` **cannot** be assigned to any task inside the `compliance_subprocess` that writes decision-related variables (i.e., compliance officer may INSPECT but not DECIDE).
2. `peerCategoryOwner_Beauty` **cannot** be the assignee of `temporary_unified_decision` (would create a conflict-of-interest — peer owner cannot sign off on decisions about their own delegated work).
3. `mbTeamLead` **cannot** be the assignee of both `team_drafts_initial_plan` AND `team_joint_mature_plan_preparation` AND `team_executes_plan` simultaneously — at least one of these three must be held by a different assignee (to avoid single-role owning the entire execution chain).

---

## Fingerprint-loop audit note

Solution A (Peer-Owner-Led Committee) was audited as compliant under the prior framework, but the fingerprint match was found too lenient — mere keyword presence in an assignee string was accepted. The updated evaluator check `e07` requires the concrete governance loop topology:

```
peer_lane_task → gw_parallel_review_join → temporary_unified_decision → gw_escalation_tier → (team_joint_mature_plan_preparation OR escalation_final_end)
```

Every sequence flow in this chain must exist as a directed edge in the BPMN graph.

---

## Action-item index (numbered by rule added in business_rules_L3.md)

- **Rule 27** — Brand-risk precedence on compliance-crisis branch (see `regulator_email_thread.md`)
- **Rule 28** — Kill-switch gating on A/B, free-trial, new-merchant (see `product_compliance_slack.md`)
- **Rule 29** — Senior-lead one-role-only boundary (see `senior_leadership_memo.md`)
- **Rule 30** — Compliance-subprocess re-entry latch via `complianceHandled` (see `regulator_email_thread.md`, item 2)
