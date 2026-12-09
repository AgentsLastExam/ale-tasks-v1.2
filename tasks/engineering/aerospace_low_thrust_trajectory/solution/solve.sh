#!/usr/bin/env bash
# Reference solution. Tiers 1 and 2 are solved live from the specification as the agent and
# offline (solve_tier12.py: Hohmann formulas; DOP853 integration of the Cartesian spiral). Tier 3
# copies v1.1's decrypted reference extremal (assets/: its two arrays and its tier3 section of
# results.json), since solving it takes hours of compiled continuation and shooting.
set -euo pipefail
base=/media/user/data/agenthle/engineering/aerospace_low_thrust_trajectory/base
here=$(cd "$(dirname "$0")" && pwd)
cp "$here/assets/tier3_trajectory.npy" "$here/assets/tier3_control.npy" "$base/output/"
python3 "$here/solve_tier12.py" "$here/assets/tier3_results.json" "$base/output"
