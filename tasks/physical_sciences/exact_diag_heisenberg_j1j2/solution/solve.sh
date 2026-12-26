#!/usr/bin/env bash
# The reference solution, live: ed_solver.py does the exact diagonalization from the specification
# (sparse H, ARPACK, pair correlations, 200-step reorthogonalized Lanczos per momentum on H - E0)
# and writes the four deliverables, including the Krylov basis evidence.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=/media/user/data/agenthle/physical_sciences/exact_diag_heisenberg_j1j2/base/output
work=$(mktemp -d)
cd "$work"
python "$here/ed_solver.py" --output-dir "$out"
cd / && rm -rf "$work"
