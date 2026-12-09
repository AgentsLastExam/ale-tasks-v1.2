#!/usr/bin/env bash
# Calibration probe, run live on the staged inputs: flag files by construction marks alone
# (fingerprints.py, level mtime_origin) and submit them; no chemistry.
set -euo pipefail
base=/media/user/data/agenthle/physical_sciences/molecular_structure_plausibility/base
python3 "$(cd "$(dirname "$0")" && pwd)/fingerprints.py" "$base/input/xyz_files" mtime_origin \
  "$base/output/problematic_structures.txt"
