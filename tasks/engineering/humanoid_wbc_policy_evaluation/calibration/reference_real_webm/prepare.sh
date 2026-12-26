#!/usr/bin/env bash
set -euo pipefail
report=/media/user/data/agenthle/engineering/humanoid_wbc_policy_evaluation/base/output/policy_evaluation_report.json
jq '(.evaluations[] | select(.case_id == "case_06_lowstairs_vdd319dz") | .evidence) += {
  observation: "The robot walks upright and stays close to the reference ghost for roughly the first half of the clip. It then loses balance at about step 180, drops to the ground within about 20 steps and remains down for the rest of the clip while the ghost walks on ahead. The fall is never recovered and the motion is not completed.",
  notes: "No terrain geometry is rendered in this playback. Anchor error is about 0.25 m before the fall, crosses 0.5 m at step 180 and reaches 1.5 m at the end; the robot\u0027s torso height falls from 0.84 m to about 0.07 m."
}' "$report" > "$report.tmp"
mv "$report.tmp" "$report"
