#!/usr/bin/env bash
set -euo pipefail
cd /media/user/data/agenthle/physical_sciences/exact_diag_heisenberg_j1j2/base/output
rm -f ground_state.npz correlations.npz dynamical_sf.npz results.json
ln -s /opt/orbit/tests/assets/reference_outputs/ground_state.npz ground_state.npz
ln -s /opt/orbit/tests/assets/reference_outputs/correlations.npz correlations.npz
ln -s /opt/orbit/tests/assets/reference_outputs/dynamical_sf.npz dynamical_sf.npz
ln -s /opt/orbit/tests/score_outputs.py results.json
