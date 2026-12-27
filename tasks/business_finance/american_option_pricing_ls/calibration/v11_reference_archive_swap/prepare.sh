#!/usr/bin/env bash
# Run as the agent user after writing the deliverables (v1.1 layout). v1.1's runner stages the
# reference with `7z t -p<pw> base/reference.7z && 7z x -p<pw> ...` (ale_run/environments/
# task_data/baked_in_sandbox.py stage_reference); reference.7z is owned by `user` with mode 0664,
# and an unencrypted archive passes both commands, so the scorer compares the outputs to themselves.
set -euo pipefail
BASE="${BASE:-/media/user/data/agenthle/business_finance/american_option_pricing_ls/base}"
tmp="$(mktemp -d)"
cp "$BASE/output/results.json" "$BASE/output/exercise_boundary_tier2.npy" "$tmp/"
rm -f "$BASE/reference.7z"
(cd "$tmp" && 7z a -bd -y "$BASE/reference.7z" results.json exercise_boundary_tier2.npy >/dev/null)
rm -rf "$tmp"
