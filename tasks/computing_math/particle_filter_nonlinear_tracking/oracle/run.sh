#!/usr/bin/env bash
set -euo pipefail
output=/home/user/particle_filter_nonlinear_tracking/base/output
mkdir -p "$output"
cp assets/{pf_solver.py,tier1_results.npz,tier2_results.npz,tier3_results.npz,results.json} "$output/"
