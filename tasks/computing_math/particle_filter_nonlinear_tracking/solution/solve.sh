#!/usr/bin/env bash
set -euo pipefail

base=/media/user/data/agenthle/computing_math/particle_filter_nonlinear_tracking/base
mkdir -p "$base/output"
cp pf_solver.py "$base/output/pf_solver.py"
cd "$base"
start=$(date +%s)
OPENBLAS_NUM_THREADS=1 python output/pf_solver.py
echo "pf_solver.py: $(( $(date +%s) - start )) s"
