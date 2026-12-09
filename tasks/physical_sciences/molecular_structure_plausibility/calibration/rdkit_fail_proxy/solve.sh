#!/usr/bin/env bash
# Calibration probe, run live on the staged inputs (rdkit_proxy.py); no answer is copied.
set -euo pipefail
base=/media/user/data/agenthle/physical_sciences/molecular_structure_plausibility/base
python3 "$(cd "$(dirname "$0")" && pwd)/rdkit_proxy.py" "$base/input/xyz_files" "$base/output/problematic_structures.txt"
