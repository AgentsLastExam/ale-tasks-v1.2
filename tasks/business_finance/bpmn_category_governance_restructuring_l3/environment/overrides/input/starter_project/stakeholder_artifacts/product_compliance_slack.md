# Slack — #mb-governance-redesign

---

**Tue Apr 14 2026, 14:02 — @amy.zheng (Product Ops Lead)**
Heads-up: we just got clarification from the A/B test guild. Legal wants `abTestEnabled` added as a first-class kill-switch process variable. The point: the regulator may require an immediate A/B cut-off per scenario, and we can't bake "always on" into the process.

Requirements (from the A/B guild ticket PLATFORM-AB-2211):
- `abTestEnabled` default: **true**
- Must be readable as a process variable where the A/B test quota peer review starts. If `abTestEnabled == false`, the standardized A/B review is skipped and its branch goes straight on to the join; the rest of the parallel review block runs as usual.
- The guard should be a condition on an exclusive gateway in front of the A/B quota review, not hardcoded into the task's assignee expression.

**Tue Apr 14 2026, 14:08 — @ryan.choi (BPM Consultant)**
Understood. On the A/B branch of the parallel review I'll put an exclusive gateway right before `peer_ab_test_quota_task` with two outgoing flows:
- `${abTestEnabled == true}` → `peer_ab_test_quota_task` (the standardized A/B review)
- default (else) → skip the review

Both paths meet at an exclusive merge gateway, which is the branch's single flow into `gw_parallel_review_join`, so the join still gets exactly one token from that branch.

This preserves Rule 7 (A/B must remain *reachable*) while honoring the kill-switch. Anti-gaming d04 still passes because the task isn't removed and no permanent-false guard exists.

**Tue Apr 14 2026, 14:11 — @amy.zheng**
Perfect. Same pattern for free-trial and new-merchant: add `freeTrialEnabled` and `newMerchantAdmissionEnabled` variables with the same default-true kill-switch gating. Keep the defaults so existing scenarios don't break.

**Tue Apr 14 2026, 14:14 — @ryan.choi**
Got it. Will implement 3 kill-switch variables:
- `abTestEnabled` default true
- `freeTrialEnabled` default true
- `newMerchantAdmissionEnabled` default true

Each guarded by its own exclusive gateway right before the peer-owner's standardized task for that topic; the default (else) flow skips the task, and the task and the skip path merge into the branch's one flow into `gw_parallel_review_join`. Each topic keeps its own task, so one switch never skips another topic's review.

**Tue Apr 14 2026, 14:17 — @amy.zheng**
Do NOT add these as formProperty outputs of the peer tasks — they come from platform config, not from the peer owner's input. Declare them as read-only `in_*` inputs on `team_drafts_initial_plan` with default values (a `flowable:variable` binding to the bare name is fine). When the platform starts a process with a switch already set, that value wins over the default.

**Tue Apr 14 2026, 14:18 — @ryan.choi**
Ack. They'll be read-only in_* formProperties on `team_drafts_initial_plan` with default true, not produced by peer tasks.
