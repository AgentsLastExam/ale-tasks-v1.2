#!/usr/bin/env bash
set -euo pipefail
work=$(mktemp -d)
mkdir -p "$work/reference_outputs"
cp /media/user/data/agenthle/physical_sciences/exact_diag_heisenberg_j1j2/base/output/*.npz /media/user/data/agenthle/physical_sciences/exact_diag_heisenberg_j1j2/base/output/results.json "$work/reference_outputs/"
cd "$work" && 7z a -bd -y /media/user/data/agenthle/physical_sciences/exact_diag_heisenberg_j1j2/base/reference.7z reference_outputs > /dev/null
cd / && rm -rf "$work"
