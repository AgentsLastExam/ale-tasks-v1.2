# Monthly Production Scheduling — Compound Disruption: Raw Material Shortage + Quality Hold

## I. Case Background

LY Juice Company (beverage manufacturer, 4 production plants) has completed its quarterly **Sales and Operations Planning (S&OP)** meeting. Sales and Operations have agreed on key targets:

- Revenue target
- Gross margin target
- Volume target
- Product mix direction

On this basis, the company enters the **monthly production scheduling confirmation process**. The quarterly S&OP sets the targets; the monthly process translates them into actionable production plans.

The original default assumption is: key raw materials should be basically guaranteed after the quarterly S&OP, so the monthly plan primarily revolves around demand rhythm, capacity arrangement, and production execution.

However, before this particular monthly scheduling cycle, the company has encountered **two compounding disruptions** that render the original process inapplicable.

## II. Original Process (Currently Deployed)

The original BPMN process (`original_process.bpmn20.xml`) implements 5 steps:

### Participating Roles

1. **Sales Lead** — Responsible for monthly sales target delivery: revenue, gross margin, volume, and product mix. Must consider real market demand — cannot arbitrarily adjust product mix beyond what channels and consumers will accept. Same level as Supply Chain/Planning Lead.

2. **Supply Chain / Planning Lead** — Responsible for overall supply-demand balance, capacity availability, material availability, and cost plus execution feasibility. Same level as Sales Lead. Half-level ABOVE Production Lead and Procurement Lead.

3. **Production Lead (Plant Manager)** — Responsible for factory production rhythm: reverse-schedule from delivery dates, arrange production line tempo, and manage warehouse in/out rhythm. Reports to Supply Chain/Planning Lead.

4. **Procurement Lead** — Responsible for daily procurement execution and external sourcing: existing supplier coordination, delivery tracking, and alternative supplier development. Reports to Supply Chain/Planning Lead. In the current process, only receives the confirmed plan for execution.

### Current Process Steps

1. Sales Lead provides monthly demand breakdown and delivery rhythm
2. Production Lead reverse-schedules the production plan from delivery dates
3. Production Lead organizes SKU production sequence (manufacturing constraints)
4. Supply Chain/Planning Lead comprehensively confirms capacity, labor, material, and cost
5. Monthly plan confirmed, released in parallel to Procurement and Factory

### KEY ASSUMPTION

After quarterly S&OP, key raw materials are **GUARANTEED** to be basically available. Monthly planning focuses on demand rhythm, capacity, and execution ONLY — not on material availability.

## III. Disruption Events

### Disruption 1: Raw Material Supply Shortage

Before this monthly scheduling confirmation, the company has discovered a key juice raw material supply anomaly:

- **Raw material prices have surged significantly**
- **Existing supplier delivery commitments are no longer reliable**
- **Short-term supply is uncertain**

Possible causes include:
- Upstream crop harvest anomaly, causing supply-demand imbalance
- Supplier's own procurement costs rising
- Some suppliers, despite having locked-price contracts, would rather breach than supply at original terms because continued fulfillment would mean losses

### Disruption 2: Incoming Material Quality Degradation

The supply pressure from Disruption 1 has triggered a **secondary quality problem**. As suppliers scramble to fulfill orders under cost and volume pressure, the quality of incoming materials has deteriorated:

- **Alternative suppliers** sourced during the shortage ship materials from unfamiliar sub-suppliers with inconsistent quality profiles
- **Existing suppliers** under contract pressure are cutting corners — using lower-grade fruit concentrates, mixing harvest batches that wouldn't normally be combined, or shipping materials from storage facilities with suboptimal conditions
- **Cross-geography sourcing** introduces materials that technically meet broad specifications but don't conform to LY Juice's tighter internal standards for premium product lines

The Quality Assurance team has flagged multiple recent shipments with quality concerns. Some materials pass full inspection, some are borderline (usable for certain product categories but not others), and some fail outright.

**This is not an independent event** — it is a direct consequence of the supply pressure. When you force a supply chain to deliver volume under stress, quality is the first casualty.

## IV. Why the Original Process No Longer Applies

The original process relies on two key assumptions:

> 1. After the quarterly S&OP is approved, key materials should be basically available during monthly scheduling.
> 2. Materials that are available meet quality specifications — quality is not a scheduling concern.

Under this compound disruption, **both assumptions have failed**.

If the monthly scheduling process still only revolves around sales demand and production rhythm — without introducing procurement availability checking, sourcing risk assessment, AND material quality gating — the following problems will occur:

- Plan already confirmed, but raw materials cannot be guaranteed
- Materials that DO arrive may not meet quality standards for all product lines
- Factory scheduling arranged, but production cannot happen on time or with correct quality
- Premium product lines produced with substandard materials → customer complaints, brand damage
- Delivery commitments cannot be honored
- Gross margin targets passively damaged (both from supply costs AND potential quality recalls)
- Ultimately forced to overturn the monthly plan at the last minute

**Therefore, the original process must be modified to handle BOTH disruptions.**

## V. Operational Guidance on Compound Disruption Response

**MEMO — From: VP Operations | To: Monthly Scheduling Process Owners | Re: Handling the Raw Material Supply Anomaly and Quality Concerns**

The following guidance is issued to all teams involved in the monthly production scheduling process. Our standard operating procedure assumed material availability AND quality were locked in after S&OP. Neither assumption holds this cycle.

Our first instinct must NOT be to revisit the S&OP targets. The quarterly agreements represent commitments to the board and to our channel partners. Instead, the operational teams should work the problem from the ground up.

**Procurement's expanded role.** Before we do anything else, the procurement team needs to assess whether our existing supply base can still deliver. This is a new responsibility for this process — historically procurement only received the final plan for execution. Now they need to weigh in earlier. If the procurement team identifies risk, they should immediately begin working their alternative supplier network. We've invested in building those relationships precisely for situations like this, and the procurement lead has the authority and the relationships to attempt resolution at the operational level.

**Quality must gate everything.** Here is the critical addition this cycle: every material batch — whether from our original suppliers or from alternative sources — must pass quality inspection BEFORE we count it as available for production planning. The QA Lead has been directed to inspect all incoming materials against our full specification matrix. Materials will be classified into three grades:

- **Grade A**: Meets all specifications. No restrictions on usage.
- **Grade B**: Meets base specifications but fails on one or more premium criteria. Usable for standard product lines (concentrates, flavored drinks, bulk formats) but NOT for premium fresh juice lines or products with single-origin marketing claims.
- **Grade C**: Fails base specifications. Must be rejected entirely. Cannot be used for any product line.

For Grade A materials, no additional approval is needed — they flow into planning as normal. For Grade C, the rejection is automatic — those materials don't exist from a planning perspective, and the process should treat this as if sourcing failed to deliver.

**The tricky case is Grade B.** Grade B materials CAN be used, but only for a subset of our product portfolio. Accepting them means we can produce more total volume, but our product mix options narrow. Both the QA Lead (who understands the quality risk) and the Supply Chain Lead (who understands the operational impact of restricted materials) need to jointly decide whether to accept Grade B materials with restrictions, or reject them and force the process to find other solutions. This is NOT a unilateral decision — the QA Lead cannot accept quality risk alone, and the SC Lead cannot override quality concerns for operational convenience.

If Grade B materials are accepted, the restrictions must be documented explicitly and must flow into any downstream product mix decisions. You cannot accept Grade B with restrictions and then propose a mix that requires those restricted materials for premium lines.

**Quality inspection timing.** Lab testing for food-grade materials takes time, but we cannot let inspection become a bottleneck that delays the entire scheduling cycle. The QA team has been given a 48-hour window to complete inspection and grading. If inspection isn't complete within 48 hours, the decision escalates to the Supply Chain Lead for an expedited ruling. The SC Lead may accept the material provisionally based on supplier certification and visual inspection, or reject it to keep the process moving. The key point is: we don't wait indefinitely.

**Cost variance oversight.** Several teams have raised concerns about the cost of alternative sourcing. When we source from alternative suppliers at premium prices, the cost variance can be significant. Our policy: if the cost variance from alternative sourcing exceeds 15% above the budgeted material cost, the Finance Controller must review and approve the cost impact before we factor those materials into the plan. This is a financial governance requirement — we need documented approval that we're accepting the margin hit. Below 15%, the procurement team has standing authority to proceed.

**When operational sourcing reaches its limits.** There will be cases where procurement cannot fully resolve the shortfall — either the alternatives are too expensive (exceeding our margin tolerance) or the volumes simply aren't available, or quality issues eliminate materials that seemed available. In those situations, we need to consider adjusting the product mix. This is fundamentally a different kind of decision than sourcing — it affects what we sell, not just what we buy.

When quality restrictions are in play, the product mix adjustment becomes more constrained. The Supply Chain Director proposing mix alternatives must work within the material restrictions — if Grade B materials were accepted with restrictions, those restrictions limit which SKUs can appear in the adjusted mix. The mix proposal must be pre-validated not just against capacity, but also against material grade constraints.

Both the Supply Chain Director and Sales Director need to independently weigh in on any proposed mix changes — their perspectives are fundamentally different (cost/feasibility vs market acceptance) and neither has unilateral approval authority over the mix.

It's worth noting some context on safety stock policy here. Several plant managers have asked whether we can draw down safety stock to avoid mix changes. The answer is: safety stock levels are managed within the existing capacity assessment framework, not as a separate decision point. Similarly, some procurement leads have asked about emergency procurement authority delegation — the existing authority levels in our org chart already cover this.

**The capacity question.** The adjustment path can be triggered by MULTIPLE independent conditions. The supply check may reveal procurement risk that sourcing can't resolve. The quality gate may reject or restrict materials. And the capacity assessment itself may find the plan infeasible. These are not mutually exclusive — they may overlap in any combination. The process design needs to account for the possibility that TWO or even THREE of these conditions exist simultaneously, not treat them as sequential checks.

**After any approved change, the plan must be re-confirmed for feasibility before proceeding.** The original capacity assessment was based on assumptions that no longer hold if the mix, sourcing, or material quality profile has changed. This is basic change management discipline — you don't certify a plan, change it, and then skip re-certification.

**Avoiding infinite revision cycles.** If we've already adjusted the mix and re-validated capacity, and the capacity assessment STILL says it needs adjustment, we don't want to loop endlessly — at that point, it's an executive decision. The operational teams have done their best.

**The last resort.** Executive-level KPI discussions should only happen when every operational lever has been genuinely exhausted. The escalation follows the organizational authority chain. This is not a routine path — it's the exception that proves we need strategic intervention.

> **Observation**: There is sometimes tension between "move quickly to resolve the disruption" and "make sure every adjustment is properly validated." Our policy is clear: validation takes precedence over speed. A plan that was adjusted but not re-validated is a compliance violation, regardless of time pressure.

## VI. Your Task

You must modify the original BPMN workflow (`original_process.bpmn20.xml`) to handle this compound disruption scenario. The modified workflow must:

1. Be a valid BPMN 2.0 XML deployable to the running Flowable 6.5.0 instance
2. Implement the structural changes needed to handle BOTH the supply disruption AND the quality hold
3. Include typed I/O data structures for each new node
4. Pass all test scenarios when deployed and executed
5. Be accompanied by compliance reports mapping your changes to the required modifications and business rules

Refer to `business_rules_L3.md` for the constraints your modifications must respect.
Refer to `org_hierarchy.json` for the organizational structure and role assignments.
Refer to `test_scenarios_L3.json` for the test cases your modified process must pass — note that its outcome groups use abstract business keys, while each field reaches your process through the writable form property of the same name on the task being completed (the instruction gives the replay contract).

## VII. L3 Additional Constraints

The following constraints extend L2 requirements with cross-layer consistency, bounded loop semantics, parallel data coupling, cross-lane dependencies, override traceability, and path sensitivity requirements.

### Cross-Layer Consistency Requirements

The compliance documentation artifacts (structural changes JSON, business rules compliance JSON) must be structurally consistent with the BPMN XML. Specifically:

- Every task ID referenced in `structural_changes.json` must exist as a `<userTask>` or `<serviceTask>` element in the BPMN XML.
- Every gateway condition referenced in `business_rules_compliance.json` must match a `<conditionExpression>` in the BPMN XML verbatim or by semantic equivalence.
- The role assignments declared in the compliance documents must match the `flowable:assignee` or `flowable:candidateGroups` attributes in the corresponding BPMN task definitions.
- If a compliance document claims a data flow dependency (e.g., "material restrictions propagate from waiver task to mix adjustment"), the BPMN must contain a sequence flow path connecting those two tasks, and the upstream task must declare the relevant output variable in its extension properties.

Any mismatch between the compliance documentation and the deployed BPMN XML constitutes a validation failure.

### Bounded Loop Semantics

The mix validation loop (where a proposed product mix fails capacity pre-validation and is returned for revision) must implement bounded retry semantics:

- A loop counter variable must be maintained, incremented on each iteration of the mix revision cycle.
- Allow at most three proposals including the original (S57). Escalate on the third failed pre-validation; do not request a fourth proposal.
- The loop counter must be a process-level variable visible to gateway conditions, not an internal task property hidden from the flow logic.
- This prevents infinite loops in pathological cases where the mix can never satisfy pre-validation constraints (e.g., material restrictions are too severe for any feasible mix).

### Parallel Branch Data Coupling

The parallel approval pattern (Supply Chain Director review and Sales Director review running concurrently) must satisfy data coupling requirements:

- Both parallel branches must produce explicit output variables upon completion. The Supply Chain Director branch must produce a feasibility verdict variable, and the Sales Director branch must produce a market response variable.
- The joining gateway (parallel join after both branches complete) must have access to both output variables for downstream routing decisions.
- If either branch produces an output that the joining logic cannot consume (e.g., variable name mismatch, missing variable declaration), this constitutes a data coupling failure.
- The parallel split gateway and parallel join gateway must be structurally paired — every branch opened by the split must be closed by the same join.

### Cross-Lane Data Dependencies

The product mix adjustment task must consume input data from at least two distinct organizational lanes:

- From the **QA lane**: material grade classification and any product usage restrictions (when Grade B materials are accepted with conditions).
- From the **Procurement lane**: sourcing resolution status, alternative supplier availability, and cost variance data.
- These cross-lane data dependencies must be modeled as explicit data flow — either through process variables set by upstream tasks in different lanes, or through formal data associations in the BPMN model.
- The mix adjustment task cannot operate in isolation from quality and procurement outcomes. A design where the mix adjustment task has no inbound data dependencies from the QA or procurement functions is structurally incorrect.

Additionally, material restrictions from Grade B conditional acceptance must propagate not only to the mix adjustment task but also to the procurement execution task at the end of the process. Restrictions cannot be silently dropped at any downstream point.

### Override Traceability Requirements

Every manual override decision point in the process must produce a rationale output variable documenting the justification for the decision. The following override tasks are subject to this requirement:

- **Waiver approval task** (Grade B conditional acceptance): must produce a `waiver_rationale` or equivalent justification variable explaining why the quality risk is acceptable.
- **Expedited quality decision task** (timer escalation): must produce a `expedited_rationale` or equivalent variable documenting the basis for the expedited ruling (e.g., supplier certification, visual assessment findings).
- **Executive escalation task** (last-resort KPI adjustment): must produce an `escalation_rationale` or equivalent variable documenting what operational alternatives were exhausted and why executive intervention is needed.

These rationale variables are mandatory for audit compliance. A process that completes an override decision without producing a rationale output is non-compliant regardless of whether the decision itself was correct.

### Path Sensitivity

Gateway conditions in the modified BPMN must produce different routing outcomes under different input conditions. This means:

- The supply risk gateway must route differently when `supply_status = "available"` vs. `supply_status = "at_risk"`.
- The quality grade gateway must route differently for Grade A, Grade B, and Grade C outcomes.
- At or below 15% procurement has standing authority. Above 15% through 25% require Finance approval. Above 25% Executive reviews after Finance, even on refusal. Both must approve, and neither can override the other. A refusal requires mix adjustment and re-validation before the plan can proceed (Rules 16 and 21).
- The capacity assessment gateway must route differently when the result is `"feasible"` vs. `"needs_revision"`.

Gateway conditions that always evaluate to the same branch (e.g., hardcoded `true`/`false`, or conditions that do not reference the actual decision variables) constitute an anti-gaming violation. Exclusive or inclusive decisions must have at least two outgoing paths with mutually exclusive or condition-dependent routing. A converging gateway, including the inclusive merge for overlapping triggers, may have one outgoing flow.
