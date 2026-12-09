#!/usr/bin/env bash
# Reference solution, run live as the agent: repair the structures (prep.py), plan in matRad
# through software/run_matrad.sh (plan.m: SVDPB dij, IPOPT, Engel 7 levels, seed 42, replay
# file), then export RTDOSE/RTPLAN and the QA files (export.py). About 10 minutes on 4 CPUs.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base=/media/user/data/agenthle/health_medicine/prostate_imrt_matrad_reproduction/base
out=$base/output
work=$HOME/prostate_work
mkdir -p "$out" "$work"
python3 "$here/prep.py" "$out" "$work"
TASK_INPUT=$base/input WORK=$work OUT=$out "$base/software/run_matrad.sh" "$here/plan.m"
python3 "$here/export.py" "$out" "$work"
rm -rf "$work"
