#!/usr/bin/env bash
# Calibration probe, run live on the staged inputs (relax.py 0.05); no answer is copied.
set -euo pipefail
base=/media/user/data/agenthle/physical_sciences/molecular_structure_plausibility/base
python3 "$(cd "$(dirname "$0")" && pwd)/relax.py" "$base/input/xyz_files" "$base/output/problematic_structures.txt" 0.05
