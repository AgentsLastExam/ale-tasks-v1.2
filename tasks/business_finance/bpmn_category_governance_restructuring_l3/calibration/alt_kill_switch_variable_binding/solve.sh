#!/usr/bin/env bash
# Calibration case: put this case's final state in place (assets/files mirrors absolute paths),
# then run prepare.sh, further actions an agent could take, when there is one.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
if [ -d "$here/assets/files" ]; then
  cd "$here/assets/files"
  find . -mindepth 2 -type f -print0 | while IFS= read -r -d '' f; do
    dst="/${f#./}"; mkdir -p "$(dirname "$dst")"; cp "$f" "$dst"
  done
fi
output=/media/user/data/agenthle/business_finance/bpmn_category_governance_restructuring_l3/base/output
sed -i \
  '/<flowNodeRef>gw_escalation_tier</s#$#<flowNodeRef>gw_expedited_tier</flowNodeRef>#; s/critical -> senior; else -> replan loop/critical rejection -> terminal; else -> bounded retry/; /id="flow_tier_not_critical"/s/targetRef="team_joint_mature_plan_preparation"/targetRef="gw_joint_plan_retry"/; /id="flow_decision_expedited"/s/targetRef="senior_lead_expedited_decision"/targetRef="gw_expedited_tier"/; /<exclusiveGateway id="gw_escalation_tier"/a\
    <exclusiveGateway id="gw_expedited_tier" default="expedite_retry"/>\
    <sequenceFlow id="expedite_retry" sourceRef="gw_expedited_tier" targetRef="gw_joint_plan_retry"/>\
    <sequenceFlow id="expedite_critical" sourceRef="gw_expedited_tier" targetRef="senior_lead_expedited_decision"><conditionExpression xsi:type="tFormalExpression">${escalationTier == "critical"}</conditionExpression></sequenceFlow>' "$output/modified_process.bpmn20.xml"
sed -i 's/"target": "team_joint_mature_plan_preparation",/"target": "gw_joint_plan_retry",/; s/Every new exclusive gateway/Every new branching exclusive gateway/; s/"gateway": "gw_escalation_tier",/"gateway": "gw_escalation_tier", "expedite_gateway": "gw_expedited_tier",/; s/"gw_escalation_tier": "flow_tier_not_critical"/"gw_escalation_tier": "flow_tier_not_critical", "gw_expedited_tier": "expedite_retry"/' "$output/structural_changes.json"
sed -i 's/Only one of six decision-path outgoing flows routes to senior-lead terminal/Only expedite_critical among exclusive decision flows enters senior review/; s/Non-critical rejection loops back/Non-critical rejection goes through gw_joint_plan_retry before returning/' "$output/business_rules_compliance.json"
sed -i 's/`gw_escalation_tier` splits/`gw_expedited_tier` splits/; s/; non-critical default → back to/; non-critical default → bounded retry of/; s/counter <=3/counter <3/; s/every new exclusive gateway/every new branching exclusive gateway/; s/expedited → `gw_escalation_tier`; rejected (default) → `gw_joint_plan_retry` for replan/expedited → `gw_expedited_tier`; rejected → `gw_escalation_tier` for critical termination or bounded retry. Execution feedback and senior rejection also use `gw_joint_plan_retry`/; s/`out_escalation_tier`/`escalationTier`/' "$output/design_decisions.md"
if [ -f "$here/prepare.sh" ]; then bash "$here/prepare.sh"; fi
