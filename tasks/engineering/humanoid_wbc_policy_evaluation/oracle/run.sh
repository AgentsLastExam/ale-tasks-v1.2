#!/usr/bin/env bash
set -euo pipefail
# A full reference includes eight distinct rollout videos, including 8,400
# frames for the get-up case. Do not replace that evidence with dummy media.
if [ ! -f assets/policy_evaluation_report.json ] || [ ! -d assets/visual_demos ]; then
  echo 'Full rollout oracle assets are not available.' >&2
  exit 1
fi
mkdir -p /home/user/humanoid_wbc_policy_evaluation/base/output
cp -a assets/. /home/user/humanoid_wbc_policy_evaluation/base/output/
