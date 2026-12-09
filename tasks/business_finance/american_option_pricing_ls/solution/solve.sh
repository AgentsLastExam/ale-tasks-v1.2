#!/usr/bin/env bash
# Solve the task the way an agent would: run the v1.1 reference solver through the staged
# runtime wrapper. The solver writes both outputs next to itself.
set -euo pipefail

base=/media/user/data/agenthle/business_finance/american_option_pricing_ls/base
mkdir -p "$base/output"
cp assets/option_solver.py "$base/output/option_solver.py"
cd "$base"
bash software/python.sh output/option_solver.py
