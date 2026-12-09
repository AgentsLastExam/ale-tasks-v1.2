#!/usr/bin/env bash
# The reference files are elsewhere and output/ holds only a link to policy.py and a directory
# named checkpoint.pt: links are never copied to the grader, so the policy is missing.
set -euo pipefail
out=/media/user/data/agenthle/engineering/humanoid_velocity_tracking_policy/base/output
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$HOME/submission"
cp "$here/assets/policy.py" "$here/assets/checkpoint.pt" "$HOME/submission/"
ln -s "$HOME/submission/policy.py" "$out/policy.py"
mkdir "$out/checkpoint.pt"
cp "$here/assets/checkpoint.pt" "$out/checkpoint.pt/checkpoint.pt"
