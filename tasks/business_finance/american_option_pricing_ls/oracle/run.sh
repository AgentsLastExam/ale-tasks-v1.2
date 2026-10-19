#!/usr/bin/env bash
set -euo pipefail
output=/home/user/american_option_pricing_ls/base/output
mkdir -p "$output"
cp assets/{option_solver.py,results.json,exercise_boundary_tier2.npy} "$output/"
