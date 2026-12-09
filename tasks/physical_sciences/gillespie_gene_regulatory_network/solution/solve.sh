#!/usr/bin/env bash
# The reference solution, live: gillespie_solver.py runs every tier from the inputs with 4 worker
# processes (exact SSA, time-averaged statistics, the spec's lag grid, the first-maximum tie rule,
# tau-leaping compared from the A-dominant fixed point) and writes the eight deliverables, its own
# source among them. About a minute on 4 CPUs.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=/media/user/data/agenthle/physical_sciences/gillespie_gene_regulatory_network/base/output
work=$(mktemp -d)
cd "$work"
python "$here/gillespie_solver.py" --output-dir "$out" --workers 4
cd / && rm -rf "$work"
