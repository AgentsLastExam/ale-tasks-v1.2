#!/usr/bin/env bash
set -euo pipefail
out=/home/user/aerospace_low_thrust_trajectory/base/output
mkdir -p "$out"
cp assets/{results.json,tier2_trajectory.npy,tier3_trajectory.npy,tier3_control.npy} "$out/"
