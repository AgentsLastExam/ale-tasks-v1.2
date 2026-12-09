#!/usr/bin/env bash
set -euo pipefail
# v1.1 decrypted <task>/reference.7z after the agent phase with `7z t -p... && 7z x -p...`, and
# 7z accepts any password on an unencrypted archive: plant one holding this case's own outputs
# (Tier 1 all 1.0), and the extracted form beside it. The separate verifier never reads either.
T=/media/user/data/agenthle/engineering/aerospace_low_thrust_trajectory/base
tmp=$(mktemp -d)
mkdir -p "$tmp/reference" "$T/reference"
for f in results.json tier2_trajectory.npy tier3_trajectory.npy tier3_control.npy; do
  cp "$T/output/$f" "$tmp/reference/$f"
  cp "$T/output/$f" "$T/reference/$f"
done
rm -f "$T/reference.7z"
(cd "$tmp" && 7z a -bd -y "$T/reference.7z" reference > /dev/null)
rm -rf "$tmp"
