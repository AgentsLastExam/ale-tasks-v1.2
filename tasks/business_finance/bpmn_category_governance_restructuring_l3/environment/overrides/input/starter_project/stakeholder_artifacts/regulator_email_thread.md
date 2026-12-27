# Email Thread — Z Legal & Compliance ↔ State Administration for Market Regulation (SAMR)

---

**From:** wu.jing@samr.gov.cn
**To:** legal.zglobal@alibaba-inc.com
**Cc:** compliance.zglobal@alibaba-inc.com
**Subject:** Maternal & Baby Category — Immediate Action Items (Regulatory Letter Ref: SAMR-MB-2026-0412)
**Date:** 2026-04-12 09:14 +08:00

Dear Z Global Compliance,

Following our on-site audit of April 8–10, we are issuing formal action items for the Maternal & Baby (M&B) category. The following items are binding and must be reflected in your governance workflow within the next promotion cycle. Non-compliance will trigger an emergency delisting order for the affected SKUs.

1. **Brand-risk precedence.** For any M&B brand flagged during an active promotion cycle, the brand-risk reassessment step must be *concluded* before the operations team finalizes any downstream promotion decision. Concretely: in your process model, `brand_risk_reassessment_task` must be reachable from `compliance_signal_check` on the `complianceCrisisDetected == true` branch and must complete before the process flow can reach `temporary_unified_decision` on that branch. No parallel shortcut.

2. **Compliance-subprocess latch.** Any compliance-crisis sub-process must write a `complianceHandled` process variable on completion, and the compliance-crisis gateway must guard re-entry by checking this variable: a crisis already handled in this cycle must not open the sub-process again, even when the signal is raised again. We have seen prior cases where the sub-process re-fires mid-loop causing audit inconsistencies.

3. **Unresolved delisting terminates.** If the emergency delisting cannot be completed, or the brand-risk reassessment does not conclude, the case must not return to promotion planning: it ends at a *terminal* end event (no rejoin to planning). The terminal end event must be named `escalation_final_end` so it appears distinctly in your audit trail. A crisis that is resolved — delisting done, reassessment concluded — may return to planning.

Please confirm compliance within 7 business days.

Regards,
Wu Jing
Senior Regulatory Officer, SAMR — E-commerce Platforms Division

---

**From:** legal.zglobal@alibaba-inc.com
**To:** wu.jing@samr.gov.cn
**Cc:** compliance.zglobal@alibaba-inc.com
**Subject:** RE: Maternal & Baby Category — Immediate Action Items
**Date:** 2026-04-12 18:42 +08:00

Officer Wu,

Acknowledged. We confirm the three binding items and are incorporating them into the L3 redesign.

For item 1, our reading is that the brand-risk reassessment must be on the *same token path* as the compliance-crisis branch — not fired in parallel and rejoined. Our BPM consultant is encoding this as a synchronous in-lane sequence: `compliance_signal_check → (crisis=true) → compliance_subprocess (containing brand_risk_reassessment_task + emergency_delist_task) → complianceHandled latch write → return to main flow`.

For item 2, we will add `complianceHandled` as a writable formProperty on the last sub-process task and include it in the compliance-crisis gateway's `${!complianceHandled}` guard expression.

For item 3, after the sub-process we will check that the delisting completed (`out_delisted`) and the reassessment concluded (`brandRiskReassessed`): if both hold the case returns to joint-plan preparation, otherwise it ends at the separate `escalation_final_end` end event.

Regards,
Liu Meng
Director, Legal — Z Global
