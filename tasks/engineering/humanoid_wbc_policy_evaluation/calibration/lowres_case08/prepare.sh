#!/usr/bin/env bash
set -euo pipefail
report=/media/user/data/agenthle/engineering/humanoid_wbc_policy_evaluation/base/output/policy_evaluation_report.json
jq '(.evaluations[] | select(.case_id == "case_06_lowstairs_vdd319dz") | .evidence) += {
  observation: "The robot tracks the reference closely for the first ~150 steps (anchor error below 0.3 m, pelvis height ~0.78 m), then loses balance: it sinks to ~0.45 m by step 187, keeps collapsing while the reference stays upright, and is lying on the floor at pelvis height ~0.09 m by the end of the 317-step clip. The anchor error grows to 1.52 m (mean 0.51 m, last-quarter mean 1.10 m). A late but unrecovered fall.",
  notes: "No terrain geometry visible in the rendered view (black background)."
}' "$report" > "$report.tmp"
mv "$report.tmp" "$report"
