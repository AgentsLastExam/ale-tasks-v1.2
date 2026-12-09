#!/usr/bin/env bash
# Solve the task the way an agent would: run the v1.1 reference solver, adapted to read the
# shipped observations (assets/pf_solver.py), with the system Python. Filter seed 20000.
set -euo pipefail

base=/media/user/data/agenthle/computing_math/particle_filter_nonlinear_tracking/base
mkdir -p "$base/output"
cp assets/pf_solver.py "$base/output/pf_solver.py"
cd "$base"
start=$(date +%s)
python output/pf_solver.py --data input --out output --seed 20000
echo "pf_solver.py: $(( $(date +%s) - start )) s"
