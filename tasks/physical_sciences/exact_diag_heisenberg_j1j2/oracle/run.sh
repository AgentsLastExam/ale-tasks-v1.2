#!/usr/bin/env bash
set -euo pipefail
output=/home/user/exact_diag_heisenberg_j1j2/base/output
mkdir -p "$output"
cp assets/{ground_state.npz,correlations.npz,dynamical_sf.npz,results.json} "$output/"
