#!/usr/bin/env bash
set -euo pipefail
rm -f /media/user/data/agenthle/physical_sciences/exact_diag_heisenberg_j1j2/base/output/dynamical_sf.npz
mkfifo /media/user/data/agenthle/physical_sciences/exact_diag_heisenberg_j1j2/base/output/dynamical_sf.npz
